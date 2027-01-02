import io
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel

load_dotenv()

from auth import (
    COOKIE_NAME,
    REQUIRE_EMAIL_VERIFICATION,
    assign_thread_to_user,
    clear_session_cookie,
    create_user,
    get_current_user,
    get_optional_user,
    get_thread_owner,
    get_user_by_email,
    get_user_by_id,
    get_user_thread_ids,
    init_auth_db,
    mark_user_verified,
    public_user,
    remove_thread_ownership,
    rotate_reset_nonce,
    rotate_verify_nonce,
    send_password_reset_email,
    send_verification_email,
    set_session_cookie,
    update_user_password,
    verify_email_token,
    verify_password,
    VERIFY_EXPIRE_SECONDS,
    RESET_EXPIRE_SECONDS,
)

from chatbot.graph import build_agent_graph, get_all_threads
from chatbot.mcp import init_mcp_db, load_global_servers_from_env, mcp_manager
from chatbot.mcp.langgraph_adapter import build_mcp_tools_for_user
from chatbot.mcp.store import (
    ALLOW_STDIO,
    create_server as create_mcp_server,
    delete_server as delete_mcp_server,
    get_server_by_id as get_mcp_server_by_id,
    list_servers_for_user as list_mcp_servers_for_user,
    serialize_server_public,
    update_server as update_mcp_server,
)
from chatbot.services.chat_metadata import (
    create_chat,
    delete_chat_metadata,
    generate_thread_id,
    get_chat_threads,
    initialize_metadata_db,
    rename_chat,
    sync_existing_threads,
    touch_chat,
)
from chatbot.services.conversation import (
    delete_conversation_checkpoint,
    extract_text,
    format_message_history,
    load_conversation,
)
from chatbot.services.document_parser import extract_uploaded_file
from chatbot.ui.tool_display import get_tool_display_name, parse_tool_result

MAX_ATTACHMENT_CHARS = 1_000_000
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx"}
WEB_DIR = Path(__file__).parent / "web"

app = FastAPI(title="End-to-End Agentic Chatbot")


class _UploadedFileAdapter(io.BytesIO):
    """Mimics Streamlit's UploadedFile interface for document_parser.py."""

    def __init__(self, data: bytes, name: str, content_type: str = ""):
        super().__init__(data)
        self.name = name
        self.type = content_type
        self.size = len(data)

    def getvalue(self) -> bytes:
        return super().getvalue()


class RenameRequest(BaseModel):
    name: str


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class EmailRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    password: str


class McpServerCreateRequest(BaseModel):
    name: str
    transport: str  # "streamable_http" | "stdio"
    config: Dict[str, Any]
    secrets: Optional[Dict[str, str]] = None
    enabled: bool = True
    require_approval_all: bool = False
    sensitive_tools: Optional[List[str]] = None


class McpServerUpdateRequest(BaseModel):
    name: Optional[str] = None
    transport: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    secrets: Optional[Dict[str, str]] = None
    replace_secrets: bool = False
    enabled: Optional[bool] = None
    require_approval_all: Optional[bool] = None
    disabled_tools: Optional[List[str]] = None
    sensitive_tools: Optional[List[str]] = None


class HitlRespondRequest(BaseModel):
    thread_id: str
    decision: str  # "approve" | "deny"
    reason: str = ""


def _user_threads(user_id: str) -> List[tuple]:
    owned = get_user_thread_ids(user_id)
    return [(tid, name) for tid, name in get_chat_threads() if tid in owned]


def _ensure_thread_access(thread_id: str, user_id: str) -> None:
    owner = get_thread_owner(thread_id)
    if owner is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if owner != user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this conversation.")


def _ensure_mcp_owner(server_id: str, user_id: str, *, allow_global: bool = False) -> Dict:
    server = get_mcp_server_by_id(server_id)
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    if server["is_global"]:
        if not allow_global:
            raise HTTPException(
                status_code=403,
                detail="Global MCP servers are managed by the server environment.",
            )
        return server
    if server["owner_user_id"] != user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this MCP server.")
    return server


def _next_user_chat_name(user_id: str) -> str:
    existing = _user_threads(user_id)
    used_nums = []
    for _tid, name in existing:
        match = re.fullmatch(r"Chat\s+(\d+)", (name or "").strip())
        if match:
            used_nums.append(int(match.group(1)))
    next_num = max(used_nums, default=0) + 1
    return f"Chat {next_num}"


def _create_owned_thread(user_id: str) -> str:
    new_id = generate_thread_id()
    default_name = _next_user_chat_name(user_id)
    create_chat(new_id)
    rename_chat(new_id, default_name)
    touch_chat(new_id)
    assign_thread_to_user(new_id, user_id)
    return new_id


def _extract_tavily_sources(tool_message: ToolMessage) -> List[dict]:
    result = parse_tool_result(tool_message)
    if isinstance(result, dict):
        sources = result.get("results", [])
    elif isinstance(result, list):
        sources = result
    else:
        sources = []

    cleaned = []
    seen = set()
    for src in sources:
        if not isinstance(src, dict):
            continue
        url = src.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        domain = urlparse(url).netloc
        if domain.startswith("www."):
            domain = domain[4:]
        cleaned.append({
            "title": src.get("title", "Open source"),
            "url": url,
            "domain": domain,
        })
    return cleaned


def _extract_rag_sources(tool_message: ToolMessage) -> List[dict]:
    content = extract_text(tool_message.content)
    matches = re.findall(r"\[SOURCE:\s*(.*?)\s*\|\s*PAGE:\s*(.*?)\]", content)
    cleaned = []
    seen = set()
    for source, page in matches:
        key = (source, page)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append({"source": source, "page": page})
    return cleaned


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _friendly_tool_label(tool_name: str, mcp_label_map: Dict[str, str]) -> str:
    if tool_name in mcp_label_map:
        return mcp_label_map[tool_name]
    return get_tool_display_name(tool_name)


def _stream_agent_events(
    *,
    agent: Any,
    graph_input: Any,
    thread_id: str,
    mcp_label_map: Dict[str, str],
    meta_payload: Optional[Dict[str, Any]] = None,
):
    if meta_payload is not None:
        yield _sse(meta_payload)

    config = {"configurable": {"thread_id": thread_id}}
    interrupted = False

    try:
        for stream_mode, chunk in agent.stream(
            graph_input,
            config=config,
            stream_mode=["messages", "updates"],
        ):
            if stream_mode == "messages":
                msg_chunk, metadata = chunk
                if metadata.get("langgraph_node") != "chat_node":
                    continue
                if not isinstance(msg_chunk, AIMessage):
                    continue
                text = extract_text(msg_chunk.content)
                if text:
                    yield _sse({"type": "token", "text": text})

            elif stream_mode == "updates":
                if "__interrupt__" in chunk:
                    raw_interrupts = chunk.get("__interrupt__") or ()
                    actions: List[Dict[str, Any]] = []
                    for item in raw_interrupts:
                        val = getattr(item, "value", item)
                        if isinstance(val, dict) and isinstance(val.get("actions"), list):
                            actions.extend(val["actions"])
                    interrupted = True
                    yield _sse({
                        "type": "hitl_required",
                        "thread_id": thread_id,
                        "actions": actions,
                    })
                    continue

                for node_name, node_update in chunk.items():
                    if not isinstance(node_update, dict):
                        continue
                    msgs = node_update.get("messages", [])
                    if node_name == "chat_node":
                        for msg in msgs:
                            if not isinstance(msg, AIMessage):
                                continue
                            for tc in getattr(msg, "tool_calls", []):
                                tool_name = tc.get("name", "tool")
                                tool_args = tc.get("args", {})
                                detail = ""
                                if isinstance(tool_args, dict):
                                    if "query" in tool_args:
                                        detail = str(tool_args.get("query", ""))
                                    elif "expression" in tool_args:
                                        detail = str(tool_args.get("expression", ""))
                                    elif "symbol" in tool_args:
                                        detail = str(tool_args.get("symbol", ""))
                                    elif "location" in tool_args:
                                        detail = str(tool_args.get("location", ""))
                                    elif "text" in tool_args:
                                        detail = str(tool_args.get("text", ""))
                                    elif "note_id" in tool_args:
                                        detail = str(tool_args.get("note_id", ""))
                                yield _sse({
                                    "type": "tool_start",
                                    "tool": tool_name,
                                    "label": _friendly_tool_label(tool_name, mcp_label_map),
                                    "detail": detail,
                                })

                    elif node_name == "tools":
                        for msg in msgs:
                            if not isinstance(msg, ToolMessage):
                                continue
                            tool_name = msg.name or "Unknown Tool"
                            sources = []
                            source_kind = None
                            if "tavily" in tool_name.lower() or "search" in tool_name.lower():
                                sources = _extract_tavily_sources(msg)
                                source_kind = "web"
                            elif tool_name == "rag_tool":
                                sources = _extract_rag_sources(msg)
                                source_kind = "rag"
                            yield _sse({
                                "type": "tool_end",
                                "tool": tool_name,
                                "label": _friendly_tool_label(tool_name, mcp_label_map),
                                "source_kind": source_kind,
                                "sources": sources,
                            })

        touch_chat(thread_id)
        if not interrupted:
            yield _sse({"type": "done"})
    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})


@app.on_event("startup")
def on_startup():
    initialize_metadata_db()
    sync_existing_threads(get_all_threads())
    init_auth_db()
    init_mcp_db()
    load_global_servers_from_env()


@app.on_event("shutdown")
def on_shutdown():
    mcp_manager.shutdown_all()


# ---------------------------------------------------------------------------
# Authentication API Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/auth/signup")
def auth_signup(body: SignupRequest, response: Response):
    try:
        user = create_user(body.name, body.email, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if REQUIRE_EMAIL_VERIFICATION:
        try:
            send_verification_email(user)
        except Exception as exc:
            print(f"[AUTH EMAIL ERROR] Verification email failed: {exc}")
        return {
            "auto_logged_in": False,
            "message": "Account created. Check your email (or server terminal in dev mode) to verify your account before signing in.",
        }

    mark_user_verified(user["id"])
    user = get_user_by_id(user["id"]) or user
    set_session_cookie(response, user)
    return {"auto_logged_in": True, "user": public_user(user)}


@app.post("/api/auth/login")
def auth_login(body: LoginRequest, response: Response):
    user = get_user_by_email(body.email)
    if not user or not verify_password(user["password_hash"], body.password):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if REQUIRE_EMAIL_VERIFICATION and not user["is_verified"]:
        raise HTTPException(
            status_code=403,
            detail="Please verify your email address before signing in.",
        )

    set_session_cookie(response, user)
    return {"user": public_user(user)}


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    clear_session_cookie(response)
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(response: Response, user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return {"user": public_user(user)}


@app.get("/api/auth/verify-email")
def auth_verify_email(token: str):
    data = verify_email_token(token, "verify", VERIFY_EXPIRE_SECONDS)
    if not data:
        return RedirectResponse(url="/login?verify_error=1", status_code=302)
    user = get_user_by_id(str(data.get("uid", "")))
    if not user or user["verify_nonce"] != data.get("nonce"):
        return RedirectResponse(url="/login?verify_error=1", status_code=302)
    mark_user_verified(user["id"])
    return RedirectResponse(url="/login?verified=1", status_code=302)


@app.post("/api/auth/resend-verification")
def auth_resend_verification(body: EmailRequest):
    user = get_user_by_email(body.email)
    if user and not user["is_verified"]:
        new_nonce = rotate_verify_nonce(user["id"])
        user["verify_nonce"] = new_nonce
        try:
            send_verification_email(user)
        except Exception as exc:
            print(f"[AUTH EMAIL ERROR] Resend verification failed: {exc}")
    return {"message": "If your account exists and is unverified, a fresh verification link has been sent."}


@app.post("/api/auth/forgot-password")
def auth_forgot_password(body: EmailRequest):
    user = get_user_by_email(body.email)
    if user:
        new_nonce = rotate_reset_nonce(user["id"])
        user["reset_nonce"] = new_nonce
        try:
            send_password_reset_email(user)
        except Exception as exc:
            print(f"[AUTH EMAIL ERROR] Password reset email failed: {exc}")
    return {"message": "If an account exists for that email, a password reset link has been sent."}


@app.post("/api/auth/reset-password")
def auth_reset_password(body: ResetPasswordRequest):
    data = verify_email_token(body.token, "reset", RESET_EXPIRE_SECONDS)
    if not data:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")
    user = get_user_by_id(str(data.get("uid", "")))
    if not user or user["reset_nonce"] != data.get("nonce"):
        raise HTTPException(status_code=400, detail="This reset link has already been used or expired.")
    try:
        update_user_password(user["id"], body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


# ---------------------------------------------------------------------------
# MCP Server Management API (strictly authenticated & user-isolated)
# ---------------------------------------------------------------------------
@app.get("/api/mcp/servers")
def list_mcp_servers(response: Response, user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    servers = [serialize_server_public(s) for s in list_mcp_servers_for_user(user["id"])]
    return {
        "servers": servers,
        "allow_stdio": ALLOW_STDIO,
    }


@app.post("/api/mcp/servers")
def add_mcp_server(body: McpServerCreateRequest, user: dict = Depends(get_current_user)):
    try:
        created = create_mcp_server(
            name=body.name,
            transport=body.transport,
            config=body.config,
            owner_user_id=user["id"],
            is_global=False,
            secrets_dict=body.secrets,
            enabled=body.enabled,
            require_approval_all=body.require_approval_all,
            sensitive_tools=body.sensitive_tools,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"server": serialize_server_public(created)}


@app.patch("/api/mcp/servers/{server_id}")
def edit_mcp_server(
    server_id: str,
    body: McpServerUpdateRequest,
    user: dict = Depends(get_current_user),
):
    _ensure_mcp_owner(server_id, user["id"], allow_global=False)
    try:
        updated = update_mcp_server(
            server_id,
            name=body.name,
            transport=body.transport,
            config=body.config,
            secrets_dict=body.secrets,
            replace_secrets=body.replace_secrets,
            enabled=body.enabled,
            require_approval_all=body.require_approval_all,
            disabled_tools=body.disabled_tools,
            sensitive_tools=body.sensitive_tools,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    return {"server": serialize_server_public(updated)}


@app.delete("/api/mcp/servers/{server_id}")
def remove_mcp_server(server_id: str, user: dict = Depends(get_current_user)):
    _ensure_mcp_owner(server_id, user["id"], allow_global=False)
    try:
        mcp_manager.disconnect_server(server_id, user["id"])
    except Exception:
        pass
    delete_mcp_server(server_id)
    return {"deleted": server_id}


@app.post("/api/mcp/servers/{server_id}/connect")
def connect_mcp_server(server_id: str, user: dict = Depends(get_current_user)):
    _ensure_mcp_owner(server_id, user["id"], allow_global=True)
    try:
        tools = mcp_manager.connect_server(server_id, user["id"])
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    refreshed = get_mcp_server_by_id(server_id)
    return {
        "server": serialize_server_public(refreshed) if refreshed else None,
        "tools": tools,
    }


@app.post("/api/mcp/servers/{server_id}/disconnect")
def disconnect_mcp_server(server_id: str, user: dict = Depends(get_current_user)):
    _ensure_mcp_owner(server_id, user["id"], allow_global=True)
    try:
        mcp_manager.disconnect_server(server_id, user["id"])
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    refreshed = get_mcp_server_by_id(server_id)
    return {"server": serialize_server_public(refreshed) if refreshed else None}


@app.post("/api/mcp/servers/{server_id}/discover")
def discover_mcp_server_tools(server_id: str, user: dict = Depends(get_current_user)):
    _ensure_mcp_owner(server_id, user["id"], allow_global=True)
    try:
        tools = mcp_manager.discover_tools(server_id, user["id"])
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    refreshed = get_mcp_server_by_id(server_id)
    return {
        "server": serialize_server_public(refreshed) if refreshed else None,
        "tools": tools,
    }


# ---------------------------------------------------------------------------
# User-Scoped Conversation Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/threads")
def list_threads(response: Response, user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    threads = _user_threads(user["id"])
    return {
        "threads": [
            {"id": tid, "name": name}
            for tid, name in threads
        ]
    }


@app.post("/api/threads")
def create_new_thread(user: dict = Depends(get_current_user)):
    new_id = _create_owned_thread(user["id"])
    threads = _user_threads(user["id"])
    name = next((n for tid, n in threads if tid == new_id), "New conversation")
    return {"id": new_id, "name": name}


@app.get("/api/threads/{thread_id}")
def get_thread_messages(thread_id: str, response: Response, user: dict = Depends(get_current_user)):
    _ensure_thread_access(thread_id, user["id"])
    response.headers["Cache-Control"] = "no-store"
    touch_chat(thread_id)
    raw_messages = load_conversation(thread_id)
    messages = format_message_history(raw_messages)
    return {"thread_id": thread_id, "messages": messages}


@app.patch("/api/threads/{thread_id}")
def rename_existing_thread(thread_id: str, body: RenameRequest, user: dict = Depends(get_current_user)):
    _ensure_thread_access(thread_id, user["id"])
    new_name = body.name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="Conversation name cannot be empty.")
    rename_chat(thread_id, new_name)
    return {"id": thread_id, "name": new_name}


@app.delete("/api/threads/{thread_id}")
def delete_existing_thread(thread_id: str, user: dict = Depends(get_current_user)):
    _ensure_thread_access(thread_id, user["id"])
    delete_conversation_checkpoint(thread_id)
    delete_chat_metadata(thread_id)
    remove_thread_ownership(thread_id)
    remaining = _user_threads(user["id"])
    return {
        "deleted": thread_id,
        "threads": [{"id": tid, "name": name} for tid, name in remaining],
    }


@app.post("/api/chat/stream")
async def chat_stream(
    thread_id: str = Form(""),
    message: str = Form(""),
    files: Optional[List[UploadFile]] = File(default=None),
    user: dict = Depends(get_current_user),
):
    clean_thread_id = thread_id.strip()
    if clean_thread_id:
        _ensure_thread_access(clean_thread_id, user["id"])
    else:
        clean_thread_id = _create_owned_thread(user["id"])

    user_text = message.strip()
    attachment_contexts = []
    attachment_names = []
    warnings = []
    remaining_chars = MAX_ATTACHMENT_CHARS

    for uploaded in (files or []):
        if not uploaded.filename:
            continue
        ext = Path(uploaded.filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            warnings.append(f"Unsupported file type skipped: {uploaded.filename}")
            continue
        try:
            raw_bytes = await uploaded.read()
            adapter = _UploadedFileAdapter(
                raw_bytes,
                name=uploaded.filename,
                content_type=uploaded.content_type or "",
            )
            extracted = extract_uploaded_file(adapter)
            attachment_names.append(uploaded.filename)

            if remaining_chars <= 0:
                warnings.append(
                    "Attachment context limit reached; some contents were skipped."
                )
                break

            if len(extracted) > remaining_chars:
                extracted = extracted[:remaining_chars]
                warnings.append(
                    f"Content from {uploaded.filename} was truncated to fit the context limit."
                )

            attachment_contexts.append(
                f"\nDOCUMENT: {uploaded.filename}\n\n{extracted}\n"
            )
            remaining_chars -= len(extracted)
        except Exception as exc:
            warnings.append(f"Could not read {uploaded.filename}: {exc}")

    if not user_text and not attachment_contexts:
        raise HTTPException(
            status_code=400,
            detail="Enter a message or attach a readable PDF, TXT, or DOCX file.",
        )

    if not user_text:
        user_text = (
            "Please analyze the attached document(s) "
            "and answer using their contents."
        )

    create_chat(clean_thread_id)
    attached_context = "\n\n".join(attachment_contexts)

    user_message = HumanMessage(
        content=user_text,
        additional_kwargs={
            "attached_file_names": attachment_names,
            "attached_file_context": attached_context,
        },
    )

    mcp_tools = build_mcp_tools_for_user(user["id"])
    mcp_label_map = {
        t.name: f"{t.metadata.get('mcp_server_name', 'MCP')} · {t.metadata.get('mcp_tool_name', t.name)}"
        for t in mcp_tools
        if getattr(t, "metadata", None)
    }
    agent = build_agent_graph(mcp_tools)

    return StreamingResponse(
        _stream_agent_events(
            agent=agent,
            graph_input={"messages": [user_message]},
            thread_id=clean_thread_id,
            mcp_label_map=mcp_label_map,
            meta_payload={
                "type": "meta",
                "thread_id": clean_thread_id,
                "attachments": attachment_names,
                "warnings": warnings,
            },
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chat/hitl/respond")
async def chat_hitl_respond(
    body: HitlRespondRequest,
    user: dict = Depends(get_current_user),
):
    clean_thread_id = body.thread_id.strip()
    _ensure_thread_access(clean_thread_id, user["id"])
    decision = body.decision.strip().lower()
    if decision not in {"approve", "deny"}:
        raise HTTPException(status_code=400, detail="Decision must be 'approve' or 'deny'.")

    mcp_tools = build_mcp_tools_for_user(user["id"])
    mcp_label_map = {
        t.name: f"{t.metadata.get('mcp_server_name', 'MCP')} · {t.metadata.get('mcp_tool_name', t.name)}"
        for t in mcp_tools
        if getattr(t, "metadata", None)
    }
    agent = build_agent_graph(mcp_tools)

    return StreamingResponse(
        _stream_agent_events(
            agent=agent,
            graph_input=Command(resume={"decision": decision, "reason": body.reason.strip()}),
            thread_id=clean_thread_id,
            mcp_label_map=mcp_label_map,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    ico_path = WEB_DIR / "assets" / "favicon.ico"
    if ico_path.exists():
        return FileResponse(str(ico_path), media_type="image/x-icon")
    return FileResponse(str(WEB_DIR / "assets" / "logo.svg"), media_type="image/svg+xml")


@app.get("/login")
def serve_login(session_cookie: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)):
    if get_optional_user(session_cookie):
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(str(WEB_DIR / "login.html"), headers={"Cache-Control": "no-store"})


@app.get("/signup")
def serve_signup(session_cookie: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)):
    if get_optional_user(session_cookie):
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(str(WEB_DIR / "signup.html"), headers={"Cache-Control": "no-store"})


@app.get("/forgot-password")
def serve_forgot():
    return FileResponse(str(WEB_DIR / "forgot-password.html"), headers={"Cache-Control": "no-store"})


@app.get("/reset-password")
def serve_reset():
    return FileResponse(str(WEB_DIR / "reset-password.html"), headers={"Cache-Control": "no-store"})


@app.get("/")
def serve_index(session_cookie: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)):
    if not get_optional_user(session_cookie):
        return RedirectResponse(url="/login", status_code=302)
    return FileResponse(str(WEB_DIR / "index.html"), headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    is_prod = os.getenv("ENV", "development").lower() == "production" or bool(os.getenv("RENDER"))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=not is_prod)




