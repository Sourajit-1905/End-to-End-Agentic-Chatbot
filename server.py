import io
import json
import re
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

from chatbot.graph import chatbot, get_all_threads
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


@app.on_event("startup")
def on_startup():
    initialize_metadata_db()
    sync_existing_threads(get_all_threads())


@app.get("/api/threads")
def list_threads():
    threads = get_chat_threads()
    if not threads:
        new_id = generate_thread_id()
        create_chat(new_id)
        touch_chat(new_id)
        threads = get_chat_threads()
    return {
        "threads": [
            {"id": tid, "name": name}
            for tid, name in threads
        ]
    }


@app.post("/api/threads")
def create_new_thread():
    new_id = generate_thread_id()
    create_chat(new_id)
    touch_chat(new_id)
    threads = get_chat_threads()
    name = next((n for tid, n in threads if tid == new_id), "New conversation")
    return {"id": new_id, "name": name}


@app.get("/api/threads/{thread_id}")
def get_thread_messages(thread_id: str):
    create_chat(thread_id)
    touch_chat(thread_id)
    raw_messages = load_conversation(thread_id)
    messages = format_message_history(raw_messages)
    return {"thread_id": thread_id, "messages": messages}


@app.patch("/api/threads/{thread_id}")
def rename_existing_thread(thread_id: str, body: RenameRequest):
    new_name = body.name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="Conversation name cannot be empty.")
    rename_chat(thread_id, new_name)
    return {"id": thread_id, "name": new_name}


@app.delete("/api/threads/{thread_id}")
def delete_existing_thread(thread_id: str):
    delete_conversation_checkpoint(thread_id)
    delete_chat_metadata(thread_id)
    remaining = get_chat_threads()
    if not remaining:
        new_id = generate_thread_id()
        create_chat(new_id)
        touch_chat(new_id)
        remaining = get_chat_threads()
    return {
        "deleted": thread_id,
        "threads": [{"id": tid, "name": name} for tid, name in remaining],
    }


@app.post("/api/chat/stream")
async def chat_stream(
    thread_id: str = Form(...),
    message: str = Form(""),
    files: Optional[List[UploadFile]] = File(default=None),
):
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

    create_chat(thread_id)
    attached_context = "\n\n".join(attachment_contexts)

    user_message = HumanMessage(
        content=user_text,
        additional_kwargs={
            "attached_file_names": attachment_names,
            "attached_file_context": attached_context,
        },
    )

    def event_generator():
        yield _sse({
            "type": "meta",
            "attachments": attachment_names,
            "warnings": warnings,
        })

        config = {"configurable": {"thread_id": thread_id}}

        try:
            for stream_mode, chunk in chatbot.stream(
                {"messages": [user_message]},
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
                    for node_name, node_update in chunk.items():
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
                                    yield _sse({
                                        "type": "tool_start",
                                        "tool": tool_name,
                                        "label": get_tool_display_name(tool_name),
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
                                    "label": get_tool_display_name(tool_name),
                                    "source_kind": source_kind,
                                    "sources": sources,
                                })

            touch_chat(thread_id)
            yield _sse({"type": "done"})
        except Exception as exc:
            yield _sse({"type": "error", "message": str(exc)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(WEB_DIR / "index.html"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)









