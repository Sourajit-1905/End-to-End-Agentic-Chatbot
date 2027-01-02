"""MCP Client Lifecycle & Session Manager using the official MCP Python SDK.

Runs a single dedicated background asyncio event loop so synchronous LangGraph
ToolNode calls and async FastAPI endpoints can safely reuse persistent MCP
sessions without creating duplicate connections or leaking subprocesses.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from chatbot.mcp.store import (
    get_server_by_id,
    list_servers_for_user,
    update_server_runtime_state,
)

logger = logging.getLogger("chatbot.mcp")

CONNECT_TIMEOUT_SECONDS = float(os.getenv("MCP_CONNECT_TIMEOUT_SECONDS", "15"))
TOOL_TIMEOUT_SECONDS = float(os.getenv("MCP_TOOL_TIMEOUT_SECONDS", "30"))
MAX_TOOL_OUTPUT_CHARS = int(os.getenv("MCP_MAX_TOOL_OUTPUT_CHARS", "20000"))

try:
    from jsonschema import ValidationError as JsonSchemaValidationError
    from jsonschema import validate as jsonschema_validate
except ImportError:  # optional runtime validator
    JsonSchemaValidationError = Exception  # type: ignore[misc,assignment]
    jsonschema_validate = None


def _import_mcp_sdk():
    """Import official MCP SDK lazily, supporting both mcp v1 and v2 client names."""
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
    except ImportError as exc:
        raise RuntimeError(
            f"The official MCP SDK is not installed or failed to import ({exc}). Run: python -m pip install mcp"
        ) from exc

    try:
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError:
        try:
            from mcp.client.streamable_http import (
                streamable_http_client as streamablehttp_client,
            )
        except ImportError as exc:
            raise RuntimeError(
                f"MCP streamable HTTP client import failed ({exc})."
            ) from exc

    return ClientSession, StdioServerParameters, stdio_client, streamablehttp_client


@dataclass
class _ManagedSession:
    server_id: str
    owner_scope: str  # user_id or "global"
    session: Any
    stack: AsyncExitStack
    tools: List[Dict] = field(default_factory=list)


class MCPConnectionManager:
    """Thread-safe, multi-user MCP session manager."""

    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._loop_lock = threading.Lock()
        self._sessions: Dict[Tuple[str, str], _ManagedSession] = {}
        self._session_locks: Dict[Tuple[str, str], asyncio.Lock] = {}

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._loop_lock:
            if self._loop and self._loop.is_running():
                return self._loop
            loop = asyncio.new_event_loop()

            def _runner():
                asyncio.set_event_loop(loop)
                loop.run_forever()

            thread = threading.Thread(
                target=_runner,
                name="mcp-event-loop",
                daemon=True,
            )
            thread.start()
            self._loop = loop
            self._thread = thread
            return loop

    def _run(self, coro, timeout: float = 60.0):
        loop = self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        return future.result(timeout=timeout)

    @staticmethod
    def _scope_for(server: Dict) -> str:
        return "global" if server["is_global"] else str(server["owner_user_id"])

    def _verify_access(self, server: Dict, user_id: str) -> None:
        if not server["is_global"] and server["owner_user_id"] != user_id:
            raise PermissionError("You do not have access to this MCP server.")

    def _get_async_lock(self, key: Tuple[str, str]) -> asyncio.Lock:
        lock = self._session_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._session_locks[key] = lock
        return lock

    # -----------------------------------------------------------------------
    # Internal async operations (run on dedicated MCP event loop)
    # -----------------------------------------------------------------------
    async def _async_close_key(self, key: Tuple[str, str]) -> None:
        managed = self._sessions.pop(key, None)
        if managed is not None:
            try:
                await managed.stack.aclose()
            except Exception as exc:
                logger.warning("mcp_close_error server=%s err=%s", key[0], exc)

    async def _async_connect(self, server: Dict) -> List[Dict]:
        ClientSession, StdioServerParameters, stdio_client, streamablehttp_client = _import_mcp_sdk()
        key = (server["id"], self._scope_for(server))
        lock = self._get_async_lock(key)

        async with lock:
            # Close any stale session first to avoid duplicates/leaks
            await self._async_close_key(key)

            stack = AsyncExitStack()
            try:
                transport = server["transport"]
                cfg = server["config"]
                secrets_map = server["secrets"]

                if transport == "stdio":
                    env = {**os.environ, **secrets_map} if secrets_map else None
                    params = StdioServerParameters(
                        command=cfg["command"],
                        args=cfg.get("args", []),
                        env=env,
                        cwd=cfg.get("cwd") or None,
                    )
                    read, write = await asyncio.wait_for(
                        stack.enter_async_context(stdio_client(params)),
                        timeout=CONNECT_TIMEOUT_SECONDS,
                    )
                elif transport == "streamable_http":
                    headers = dict(secrets_map) if secrets_map else None
                    client_ctx = streamablehttp_client(
                        cfg["url"],
                        headers=headers,
                        timeout=CONNECT_TIMEOUT_SECONDS,
                    )
                    stream_tuple = await asyncio.wait_for(
                        stack.enter_async_context(client_ctx),
                        timeout=CONNECT_TIMEOUT_SECONDS,
                    )
                    # Official SDK yields (read, write, get_session_id)
                    read, write = stream_tuple[0], stream_tuple[1]
                else:
                    raise ValueError(f"Unsupported transport: {transport}")

                session = await stack.enter_async_context(ClientSession(read, write))
                await asyncio.wait_for(
                    session.initialize(),
                    timeout=CONNECT_TIMEOUT_SECONDS,
                )

                listed = await asyncio.wait_for(
                    session.list_tools(),
                    timeout=CONNECT_TIMEOUT_SECONDS,
                )
                tools_meta = []
                for t in listed.tools:
                    schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}
                    tools_meta.append(
                        {
                            "name": t.name,
                            "description": (getattr(t, "description", "") or "").strip(),
                            "input_schema": schema,
                        }
                    )

                self._sessions[key] = _ManagedSession(
                    server_id=server["id"],
                    owner_scope=key[1],
                    session=session,
                    stack=stack,
                    tools=tools_meta,
                )
                update_server_runtime_state(
                    server["id"],
                    status="connected",
                    last_error="",
                    discovered_tools=tools_meta,
                )
                logger.info(
                    "mcp_connected server=%s transport=%s tools=%d scope=%s",
                    server["id"],
                    transport,
                    len(tools_meta),
                    key[1],
                )
                return tools_meta
            except asyncio.TimeoutError:
                await stack.aclose()
                msg = f"Connection timed out after {CONNECT_TIMEOUT_SECONDS:.0f}s."
                update_server_runtime_state(server["id"], status="error", last_error=msg)
                logger.error("mcp_connect_timeout server=%s", server["id"])
                raise RuntimeError(msg)
            except Exception as exc:
                await stack.aclose()
                msg = _sanitize_error(exc)
                update_server_runtime_state(server["id"], status="error", last_error=msg)
                logger.error("mcp_connect_failed server=%s err=%s", server["id"], msg)
                raise RuntimeError(msg) from exc

    async def _async_discover(self, server: Dict) -> List[Dict]:
        key = (server["id"], self._scope_for(server))
        managed = self._sessions.get(key)
        if managed is None:
            return await self._async_connect(server)
        try:
            listed = await asyncio.wait_for(
                managed.session.list_tools(),
                timeout=CONNECT_TIMEOUT_SECONDS,
            )
            tools_meta = [
                {
                    "name": t.name,
                    "description": (getattr(t, "description", "") or "").strip(),
                    "input_schema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {},
                }
                for t in listed.tools
            ]
            managed.tools = tools_meta
            update_server_runtime_state(
                server["id"],
                status="connected",
                last_error="",
                discovered_tools=tools_meta,
            )
            return tools_meta
        except Exception:
            # Session dropped — reconnect once
            return await self._async_connect(server)

    async def _async_call_tool(
        self,
        server: Dict,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> str:
        key = (server["id"], self._scope_for(server))
        managed = self._sessions.get(key)
        if managed is None:
            await self._async_connect(server)
            managed = self._sessions.get(key)
        if managed is None:
            raise RuntimeError("Unable to establish MCP session.")

        # Validate arguments against the advertised input schema when possible
        tool_meta = next((t for t in managed.tools if t["name"] == tool_name), None)
        if tool_meta is None:
            raise ValueError(f"Tool '{tool_name}' is not advertised by server '{server['name']}'.")

        schema = tool_meta.get("input_schema") or {}
        if schema:
            _validate_arguments(arguments, schema)

        try:
            result = await asyncio.wait_for(
                managed.session.call_tool(tool_name, arguments or {}),
                timeout=TOOL_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            msg = f"Tool '{tool_name}' timed out after {TOOL_TIMEOUT_SECONDS:.0f}s."
            logger.error("mcp_tool_timeout server=%s tool=%s", server["id"], tool_name)
            raise RuntimeError(msg)
        except Exception as exc:
            # Mark disconnected if transport broke
            await self._async_close_key(key)
            update_server_runtime_state(
                server["id"],
                status="error",
                last_error=_sanitize_error(exc),
            )
            logger.error(
                "mcp_tool_failed server=%s tool=%s err=%s",
                server["id"],
                tool_name,
                _sanitize_error(exc),
            )
            raise RuntimeError(f"MCP tool execution failed: {_sanitize_error(exc)}") from exc

        return _format_tool_result(result)

    async def _async_shutdown_all(self) -> None:
        keys = list(self._sessions.keys())
        for key in keys:
            await self._async_close_key(key)

    # -----------------------------------------------------------------------
    # Public thread-safe API
    # -----------------------------------------------------------------------
    def connect_server(self, server_id: str, user_id: str) -> List[Dict]:
        server = get_server_by_id(server_id)
        if not server:
            raise KeyError("MCP server not found.")
        self._verify_access(server, user_id)
        return self._run(self._async_connect(server), timeout=CONNECT_TIMEOUT_SECONDS + 10)

    def disconnect_server(self, server_id: str, user_id: str) -> None:
        server = get_server_by_id(server_id)
        if not server:
            raise KeyError("MCP server not found.")
        self._verify_access(server, user_id)
        key = (server["id"], self._scope_for(server))
        self._run(self._async_close_key(key), timeout=15)
        update_server_runtime_state(server["id"], status="disconnected", last_error="")
        logger.info("mcp_disconnected server=%s scope=%s", server["id"], key[1])

    def discover_tools(self, server_id: str, user_id: str) -> List[Dict]:
        server = get_server_by_id(server_id)
        if not server:
            raise KeyError("MCP server not found.")
        self._verify_access(server, user_id)
        return self._run(self._async_discover(server), timeout=CONNECT_TIMEOUT_SECONDS + 10)

    def call_tool(
        self,
        server_id: str,
        user_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> str:
        server = get_server_by_id(server_id)
        if not server:
            raise RuntimeError("MCP server no longer exists.")
        self._verify_access(server, user_id)
        if not server["enabled"]:
            raise RuntimeError(f"MCP server '{server['name']}' is currently disabled.")
        if tool_name in set(server["disabled_tools"]):
            raise RuntimeError(f"Tool '{tool_name}' is disabled on '{server['name']}'.")
        return self._run(
            self._async_call_tool(server, tool_name, arguments),
            timeout=TOOL_TIMEOUT_SECONDS + CONNECT_TIMEOUT_SECONDS + 10,
        )

    def get_active_tools_for_user(self, user_id: str) -> List[Tuple[Dict, Dict]]:
        """Returns list of (server_dict, tool_meta) for enabled, connected servers."""
        items: List[Tuple[Dict, Dict]] = []
        for server in list_servers_for_user(user_id):
            if not server["enabled"] or server["status"] != "connected":
                continue
            disabled = set(server["disabled_tools"])
            for tool_meta in server["discovered_tools"]:
                if tool_meta["name"] in disabled:
                    continue
                items.append((server, tool_meta))
        return items

    def shutdown_all(self) -> None:
        if not self._loop or not self._loop.is_running():
            return
        try:
            self._run(self._async_shutdown_all(), timeout=15)
        except Exception as exc:
            logger.warning("mcp_shutdown_warning err=%s", exc)


def _validate_arguments(arguments: Dict[str, Any], schema: Dict[str, Any]) -> None:
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if jsonschema_validate is not None:
        try:
            jsonschema_validate(instance=arguments, schema=schema)
        except JsonSchemaValidationError as exc:
            raise ValueError(f"Invalid arguments for MCP tool: {exc.message}") from exc
    else:
        required = schema.get("required", [])
        if isinstance(required, list):
            missing = [key for key in required if key not in arguments]
            if missing:
                raise ValueError(f"Missing required argument(s): {', '.join(missing)}.")


def _format_tool_result(result: Any) -> str:
    """Safely convert MCP CallToolResult into bounded text for the LLM."""
    parts: List[str] = []
    content = getattr(result, "content", None) or []
    for block in content:
        text = getattr(block, "text", None)
        if text is not None:
            parts.append(str(text))
        elif isinstance(block, dict) and "text" in block:
            parts.append(str(block["text"]))
        else:
            parts.append(json.dumps(block, default=str))

    output = "\n".join(parts).strip() or "(Tool returned no content)"
    if len(output) > MAX_TOOL_OUTPUT_CHARS:
        output = output[:MAX_TOOL_OUTPUT_CHARS] + "\n...[output truncated]..."

    if getattr(result, "isError", False):
        return f"[MCP_TOOL_ERROR] {output}"
    return output


def _sanitize_error(exc: Exception) -> str:
    text = str(exc).strip() or exc.__class__.__name__
    # Never leak long stack traces or potential secrets into UI messages
    return text[:260]


mcp_manager = MCPConnectionManager()



