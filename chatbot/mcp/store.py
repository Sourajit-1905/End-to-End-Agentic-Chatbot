"""Persistent storage and secret encryption for MCP server configurations.

Stores MCP server records inside auth.db so user ownership enforces foreign-key
isolation (ON DELETE CASCADE) without modifying chatbot.db.
Secrets (HTTP headers, stdio env vars) are encrypted at rest using Fernet
derived from MCP_ENCRYPTION_KEY (or AUTH_SECRET_KEY) and are never returned to
the browser or exposed to the LLM.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional
from urllib.parse import urlparse

from auth import AUTH_DB_PATH, AUTH_SECRET_KEY

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "Missing dependency 'cryptography'. Install it with: pip install cryptography"
    ) from exc


# ---------------------------------------------------------------------------
# Security & Environment Policy
# ---------------------------------------------------------------------------
IS_PRODUCTION = (
    os.getenv("ENV", "development").lower() == "production"
    or bool(os.getenv("RENDER"))
)

ALLOW_STDIO = os.getenv(
    "MCP_ALLOW_STDIO",
    "false" if IS_PRODUCTION else "true",
).lower() == "true"

_raw_allowed_cmds = os.getenv(
    "MCP_ALLOWED_STDIO_COMMANDS",
    "python,python3,node,npx,uvx,uv",
)
ALLOWED_STDIO_COMMANDS = {
    cmd.strip().lower()
    for cmd in _raw_allowed_cmds.split(",")
    if cmd.strip()
}

ALLOW_INSECURE_HTTP = os.getenv(
    "MCP_ALLOW_INSECURE_HTTP",
    "false" if IS_PRODUCTION else "true",
).lower() == "true"

SENSITIVE_KEYWORDS = (
    "delete",
    "remove",
    "destroy",
    "drop",
    "purge",
    "wipe",
    "write",
    "update",
    "modify",
    "edit",
    "create",
    "overwrite",
    "patch",
    "insert",
    "send",
    "email",
    "post",
    "publish",
    "deploy",
    "exec",
    "execute",
    "shell",
    "bash",
    "command",
    "run",
    "transfer",
    "pay",
    "purchase",
    "charge",
    "revoke",
    "reset",
)

SUPPORTED_TRANSPORTS = {"stdio", "streamable_http"}


def _build_fernet() -> Fernet:
    raw_key = os.getenv("MCP_ENCRYPTION_KEY", "").strip() or AUTH_SECRET_KEY
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


_fernet = _build_fernet()


def encrypt_secrets(secrets_dict: Optional[Dict[str, str]]) -> str:
    if not secrets_dict:
        return ""
    cleaned = {
        str(k).strip(): str(v)
        for k, v in secrets_dict.items()
        if str(k).strip()
    }
    if not cleaned:
        return ""
    payload = json.dumps(cleaned).encode("utf-8")
    return _fernet.encrypt(payload).decode("utf-8")


def decrypt_secrets(token: str) -> Dict[str, str]:
    if not token:
        return {}
    try:
        raw = _fernet.decrypt(token.encode("utf-8"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (InvalidToken, ValueError, TypeError):
        return {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(AUTH_DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_mcp_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mcp_servers (
                id TEXT PRIMARY KEY,
                owner_user_id TEXT,
                is_global INTEGER NOT NULL DEFAULT 0,
                name TEXT NOT NULL,
                transport TEXT NOT NULL,
                config_json TEXT NOT NULL,
                secrets_enc TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                require_approval_all INTEGER NOT NULL DEFAULT 0,
                disabled_tools_json TEXT NOT NULL DEFAULT '[]',
                sensitive_tools_json TEXT NOT NULL DEFAULT '[]',
                discovered_tools_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'disconnected',
                last_error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_mcp_servers_owner ON mcp_servers(owner_user_id)"
        )


def validate_server_config(transport: str, config: Dict) -> Dict:
    t = (transport or "").strip().lower()
    if t not in SUPPORTED_TRANSPORTS:
        raise ValueError(
            f"Unsupported transport '{transport}'. Use 'streamable_http' or 'stdio'."
        )
    if not isinstance(config, dict):
        raise ValueError("Server configuration must be a JSON object.")

    if t == "streamable_http":
        url = str(config.get("url", "")).strip()
        if not url:
            raise ValueError("Streamable HTTP servers require a valid 'url'.")
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("URL must start with http:// or https:// and include a host.")
        if parsed.scheme == "http" and not ALLOW_INSECURE_HTTP:
            raise ValueError(
                "Only https:// URLs are allowed in production. Set MCP_ALLOW_INSECURE_HTTP=true only for local testing."
            )
        return {"url": url}

    # stdio transport
    if not ALLOW_STDIO:
        raise ValueError(
            "Local 'stdio' MCP servers are disabled in this environment. Use a remote 'streamable_http' server instead."
        )
    command = str(config.get("command", "")).strip()
    if not command:
        raise ValueError("stdio servers require a 'command'.")
    cmd_base = Path(command).name.lower()
    if cmd_base.endswith(".exe"):
        cmd_base = cmd_base[:-4]
    if cmd_base not in ALLOWED_STDIO_COMMANDS:
        allowed_str = ", ".join(sorted(ALLOWED_STDIO_COMMANDS))
        raise ValueError(
            f"Command '{command}' is not allowed. Permitted commands: {allowed_str}."
        )

    args = config.get("args", [])
    if isinstance(args, str):
        args = [a for a in args.split() if a]
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError("'args' must be a list of strings.")

    cwd = str(config.get("cwd", "")).strip()
    return {"command": command, "args": args, "cwd": cwd}


def _row_to_internal(row: sqlite3.Row) -> Dict:
    return {
        "id": row["id"],
        "owner_user_id": row["owner_user_id"],
        "is_global": bool(row["is_global"]),
        "name": row["name"],
        "transport": row["transport"],
        "config": json.loads(row["config_json"] or "{}"),
        "secrets": decrypt_secrets(row["secrets_enc"]),
        "secret_keys": sorted(decrypt_secrets(row["secrets_enc"]).keys()),
        "enabled": bool(row["enabled"]),
        "require_approval_all": bool(row["require_approval_all"]),
        "disabled_tools": json.loads(row["disabled_tools_json"] or "[]"),
        "sensitive_tools": json.loads(row["sensitive_tools_json"] or "[]"),
        "discovered_tools": json.loads(row["discovered_tools_json"] or "[]"),
        "status": row["status"],
        "last_error": row["last_error"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def serialize_server_public(server: Dict) -> Dict:
    """Safe API representation — never exposes raw secret values."""
    return {
        "id": server["id"],
        "is_global": server["is_global"],
        "name": server["name"],
        "transport": server["transport"],
        "config": server["config"],
        "secret_keys": server["secret_keys"],
        "enabled": server["enabled"],
        "require_approval_all": server["require_approval_all"],
        "disabled_tools": server["disabled_tools"],
        "sensitive_tools": server["sensitive_tools"],
        "tools": server["discovered_tools"],
        "tool_count": len(server["discovered_tools"]),
        "status": server["status"],
        "last_error": server["last_error"],
        "created_at": server["created_at"],
        "updated_at": server["updated_at"],
    }


def list_servers_for_user(user_id: str) -> List[Dict]:
    """Returns global servers plus ONLY this user's private servers."""
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM mcp_servers
            WHERE is_global = 1 OR owner_user_id = ?
            ORDER BY is_global DESC, created_at ASC
            """,
            (user_id,),
        ).fetchall()
        return [_row_to_internal(r) for r in rows]


def get_server_by_id(server_id: str) -> Optional[Dict]:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM mcp_servers WHERE id = ?",
            (server_id,),
        ).fetchone()
        return _row_to_internal(row) if row else None


def create_server(
    *,
    name: str,
    transport: str,
    config: Dict,
    owner_user_id: Optional[str],
    is_global: bool = False,
    secrets_dict: Optional[Dict[str, str]] = None,
    enabled: bool = True,
    require_approval_all: bool = False,
    sensitive_tools: Optional[List[str]] = None,
    server_id: Optional[str] = None,
) -> Dict:
    clean_name = name.strip()
    if len(clean_name) < 2:
        raise ValueError("Server name must be at least 2 characters long.")
    clean_transport = transport.strip().lower()
    clean_config = validate_server_config(clean_transport, config)

    sid = server_id or f"mcp_{secrets.token_hex(6)}"
    now = _now_iso()
    enc = encrypt_secrets(secrets_dict)
    sens = json.dumps(list(dict.fromkeys(sensitive_tools or [])))

    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO mcp_servers (
                id, owner_user_id, is_global, name, transport, config_json,
                secrets_enc, enabled, require_approval_all, disabled_tools_json,
                sensitive_tools_json, discovered_tools_json, status, last_error,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, '[]', 'disconnected', '', ?, ?)
            """,
            (
                sid,
                None if is_global else owner_user_id,
                1 if is_global else 0,
                clean_name,
                clean_transport,
                json.dumps(clean_config),
                enc,
                1 if enabled else 0,
                1 if require_approval_all else 0,
                sens,
                now,
                now,
            ),
        )
    return get_server_by_id(sid)  # type: ignore[return-value]


def update_server(
    server_id: str,
    *,
    name: Optional[str] = None,
    transport: Optional[str] = None,
    config: Optional[Dict] = None,
    secrets_dict: Optional[Dict[str, str]] = None,
    replace_secrets: bool = False,
    enabled: Optional[bool] = None,
    require_approval_all: Optional[bool] = None,
    disabled_tools: Optional[List[str]] = None,
    sensitive_tools: Optional[List[str]] = None,
) -> Optional[Dict]:
    existing = get_server_by_id(server_id)
    if not existing:
        return None

    new_name = existing["name"] if name is None else name.strip()
    if len(new_name) < 2:
        raise ValueError("Server name must be at least 2 characters long.")

    new_transport = existing["transport"] if transport is None else transport.strip().lower()
    new_config = existing["config"] if config is None else config
    new_config = validate_server_config(new_transport, new_config)

    if replace_secrets:
        new_secrets_enc = encrypt_secrets(secrets_dict or {})
    else:
        new_secrets_enc = encrypt_secrets(existing["secrets"])

    new_enabled = existing["enabled"] if enabled is None else bool(enabled)
    new_req_all = (
        existing["require_approval_all"]
        if require_approval_all is None
        else bool(require_approval_all)
    )
    new_disabled = (
        existing["disabled_tools"]
        if disabled_tools is None
        else list(dict.fromkeys(str(t) for t in disabled_tools))
    )
    new_sensitive = (
        existing["sensitive_tools"]
        if sensitive_tools is None
        else list(dict.fromkeys(str(t) for t in sensitive_tools))
    )

    with _get_conn() as conn:
        conn.execute(
            """
            UPDATE mcp_servers
            SET name = ?, transport = ?, config_json = ?, secrets_enc = ?,
                enabled = ?, require_approval_all = ?, disabled_tools_json = ?,
                sensitive_tools_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_name,
                new_transport,
                json.dumps(new_config),
                new_secrets_enc,
                1 if new_enabled else 0,
                1 if new_req_all else 0,
                json.dumps(new_disabled),
                json.dumps(new_sensitive),
                _now_iso(),
                server_id,
            ),
        )
    return get_server_by_id(server_id)


def update_server_runtime_state(
    server_id: str,
    *,
    status: str,
    last_error: str = "",
    discovered_tools: Optional[List[Dict]] = None,
) -> None:
    with _get_conn() as conn:
        if discovered_tools is not None:
            conn.execute(
                """
                UPDATE mcp_servers
                SET status = ?, last_error = ?, discovered_tools_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, last_error, json.dumps(discovered_tools), _now_iso(), server_id),
            )
        else:
            conn.execute(
                """
                UPDATE mcp_servers
                SET status = ?, last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, last_error, _now_iso(), server_id),
            )


def delete_server(server_id: str) -> None:
    with _get_conn() as conn:
        conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))


def load_global_servers_from_env() -> int:
    """Sync globally configured MCP servers from MCP_GLOBAL_SERVERS_JSON env var."""
    raw = os.getenv("MCP_GLOBAL_SERVERS_JSON", "").strip()
    if not raw:
        return 0
    try:
        items = json.loads(raw)
    except ValueError:
        print("[MCP WARNING] MCP_GLOBAL_SERVERS_JSON is invalid JSON; skipping.")
        return 0
    if not isinstance(items, list):
        print("[MCP WARNING] MCP_GLOBAL_SERVERS_JSON must be a JSON array; skipping.")
        return 0

    loaded = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id", "")).strip() or f"global_{loaded + 1}"
        name = str(item.get("name", sid)).strip()
        transport = str(item.get("transport", "streamable_http")).strip()
        config = item.get("config", {})
        secrets_dict = item.get("headers") or item.get("env") or {}
        if not isinstance(secrets_dict, dict):
            secrets_dict = {}
        try:
            existing = get_server_by_id(sid)
            if existing and existing["is_global"]:
                update_server(
                    sid,
                    name=name,
                    transport=transport,
                    config=config,
                    secrets_dict=secrets_dict,
                    replace_secrets=True,
                    enabled=bool(item.get("enabled", True)),
                    require_approval_all=bool(item.get("require_approval_all", False)),
                    sensitive_tools=item.get("sensitive_tools") or [],
                )
            elif not existing:
                create_server(
                    server_id=sid,
                    name=name,
                    transport=transport,
                    config=config,
                    owner_user_id=None,
                    is_global=True,
                    secrets_dict=secrets_dict,
                    enabled=bool(item.get("enabled", True)),
                    require_approval_all=bool(item.get("require_approval_all", False)),
                    sensitive_tools=item.get("sensitive_tools") or [],
                )
            loaded += 1
        except Exception as exc:
            print(f"[MCP WARNING] Skipped global MCP server '{sid}': {exc}")
    return loaded


def is_tool_sensitive(server: Dict, tool_name: str, tool_description: str = "") -> bool:
    """Determines whether executing an MCP tool requires HITL user confirmation."""
    if server.get("require_approval_all"):
        return True
    explicit_sensitive = {t.lower() for t in server.get("sensitive_tools", [])}
    if tool_name.lower() in explicit_sensitive:
        return True
    haystack = f"{tool_name} {tool_description}".lower()
    return any(kw in haystack for kw in SENSITIVE_KEYWORDS)




























