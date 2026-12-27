from chatBot_backend import chatbot, get_all_threads
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    AIMessage,
    ToolMessage,
    SystemMessage
)


import streamlit as st
import uuid
import json
import ast

from urllib.parse import urlparse

import sqlite3
import time
import re

import io
from pypdf import PdfReader
from docx import Document



def extract_text(content):
    """
    Extracts plain text whether message content is a string or a list of blocks.
    """
    if isinstance(content, list):
        return "".join(
            block["text"] for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return content


def extract_uploaded_file(uploaded_file):
    file_name = uploaded_file.name
    file_bytes = uploaded_file.getvalue()
    extension = file_name.lower().split(".")[-1]

    if extension == "pdf":
        reader = PdfReader(io.BytesIO(file_bytes))
        pages = []

        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""

            if page_text.strip():
                pages.append(f"[PAGE {page_number}]\n{page_text}")

        extracted_text = "\n\n".join(pages)

    elif extension == "txt":
        extracted_text = file_bytes.decode(
            "utf-8-sig",
            errors="replace"
        )

    elif extension == "docx":
        document = Document(io.BytesIO(file_bytes))

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        tables = []

        for table in document.tables:
            for row in table.rows:
                tables.append(" | ".join(cell.text for cell in row.cells))

        extracted_text = "\n".join(paragraphs + tables)

    else:
        raise ValueError(f"Unsupported file format: {extension}")

    if not extracted_text.strip():
        raise ValueError(f"No readable text found in {file_name}")

    return extracted_text


def get_tool_display_name(tool_name):
    tool_name = tool_name.lower()

    tool_names = {
        "calculator": "Calculator",
        "get_stock_price": "Stock Price Lookup",
        "get_current_weather": "Weather Lookup",
        "tavily_search": "Tavily Web Search",
        "rag_tool": "Document Search (RAG)"
    }

    if "tavily" in tool_name or "search" in tool_name:
        return "Tavily Web Search"

    return tool_names.get(
        tool_name,
        tool_name.replace("_", " ").title()
    )


def parse_tool_result(tool_message):

    candidates = [
        getattr(tool_message, "artifact", None),
        tool_message.content
    ]

    for candidate in candidates:

        if isinstance(candidate, (dict, list)):
            return candidate

        if isinstance(candidate, str):

            for parser in (json.loads, ast.literal_eval):

                try:
                    return parser(candidate)
                except (ValueError, SyntaxError, TypeError):
                    continue

    return None


def display_tavily_sources(progress, tool_message):

    result = parse_tool_result(tool_message)

    if isinstance(result, dict):
        sources = result.get("results", [])

    elif isinstance(result, list):
        sources = result

    else:
        sources = []

    if not sources:
        progress.write(
            "Tavily search completed, but source URLs "
            "were not available in the returned data."
        )
        return

    progress.write("**Websites found by Tavily:**")

    displayed_urls = set()

    for source in sources:

        if not isinstance(source, dict):
            continue

        url = source.get("url")

        if not url or url in displayed_urls:
            continue

        displayed_urls.add(url)

        title = source.get("title", "Open source")

        domain = urlparse(url).netloc

        if domain.startswith("www."):
            domain = domain[4:]

        progress.write(
            f"- [{title}]({url}) · `{domain}`"
        )

def display_rag_sources(progress, tool_message):
    content = extract_text(tool_message.content)
    # Extract source filenames and page numbers
    matches = re.findall(
        r"\[SOURCE:\s*(.*?)\s*\|\s*PAGE:\s*(.*?)\]",
        content
    )

    if not matches:
        if "No relevant information" in content:
            progress.write("No relevant information found in the documents.")

        elif "RAG configuration error" in content:
            progress.write("RAG index is not configured correctly.")

        elif "RAG retrieval failed" in content:
            progress.write("Document retrieval failed.")

        return

    progress.write("**Retrieved document sources:**")

    displayed_sources = set()

    for source, page in matches:
        source_reference = (source, page)
        
        if source_reference in displayed_sources:continue

        displayed_sources.add(source_reference)
        progress.write(f"- **{source}** — Page {page}") 


# -------- Header of the ChatBot --------
st.title("End-to-End Agentic Chatbot with LangGraph")

# ---------------------------- Chat Metadata Database ----------------------------

def db_query(query, params=(), fetch=None):
    conn = sqlite3.connect("chatbot.db", timeout=30)

    try:
        cursor = conn.execute(query, params)

        if fetch == "one":
            result = cursor.fetchone()
        elif fetch == "all":
            result = cursor.fetchall()
        else:
            result = None

        conn.commit()
        return result

    finally:
        conn.close()


# Store chat names and access order
db_query("""
    CREATE TABLE IF NOT EXISTS chat_metadata (
        thread_id TEXT PRIMARY KEY,
        chat_name TEXT NOT NULL,
        created_at REAL NOT NULL,
        last_accessed REAL NOT NULL
    )
""")


def get_chat_threads():
    return db_query("""
        SELECT thread_id, chat_name
        FROM chat_metadata
        ORDER BY last_accessed DESC, created_at DESC
    """, fetch="all")


def next_chat_name():

    count = db_query(
        "SELECT COUNT(*) FROM chat_metadata",
        fetch="one"
    )[0]

    number = count + 1

    while db_query(
        "SELECT 1 FROM chat_metadata WHERE chat_name = ?",
        (f"Chat {number}",),
        fetch="one"
    ):
        number += 1

    return f"Chat {number}"


def create_chat(thread_id):

    existing = db_query(
        "SELECT 1 FROM chat_metadata WHERE thread_id = ?",
        (thread_id,),
        fetch="one"
    )

    if existing:
        return

    now = time.time()

    db_query("""
        INSERT INTO chat_metadata
        (thread_id, chat_name, created_at, last_accessed)
        VALUES (?, ?, ?, ?)
    """, (thread_id, next_chat_name(), now, now))


def touch_chat(thread_id):

    db_query("""
        UPDATE chat_metadata
        SET last_accessed = ?
        WHERE thread_id = ?
    """, (time.time(), thread_id))


def rename_chat(thread_id, new_name):

    db_query("""
        UPDATE chat_metadata
        SET chat_name = ?
        WHERE thread_id = ?
    """, (new_name, thread_id))


def sync_existing_threads():

    existing_ids = {
        row[0] for row in db_query(
            "SELECT thread_id FROM chat_metadata",
            fetch="all"
        )
    }

    # Import conversations saved before metadata was introduced
    now = time.time()

    for index, thread_id in enumerate(get_all_threads()):

        if thread_id not in existing_ids:

            chat_time = now - index

            db_query("""
                INSERT INTO chat_metadata
                (thread_id, chat_name, created_at, last_accessed)
                VALUES (?, ?, ?, ?)
            """, (
                thread_id,
                next_chat_name(),
                chat_time,
                chat_time
            ))

            existing_ids.add(thread_id)



def generate_thread_id():
    """
    Generates a new Thread ID. It generates a unique ID each time.
    """
    return str(uuid.uuid4())


 


def extract_text(content):
    """
    Extracts plain text whether message content is a string or a list of blocks.
    """
    if isinstance(content, list):
        return "".join(
            block["text"] for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return content


def load_conversation(thread_id):

    state = chatbot.get_state(
        config={
            "configurable": {
                "thread_id": thread_id
            }
        }
    )

    return state.values.get("messages", [])


def format_message_history(messages):
    temp_messages = []

    for message in messages:
        if isinstance(message, HumanMessage): role = "user"
        elif isinstance(message, AIMessage): role = "assistant"
        else:continue

        text = extract_text(message.content)

        if not text:continue

        # Restore attachment filenames in chat history
        if role == "user":
            file_names = message.additional_kwargs.get(
                "attached_file_names",
                []
            )

            if file_names:
                text += (
                    "\n\n**Attachments:** "
                    + ", ".join(f"📎 {name}" for name in file_names)
                )

        temp_messages.append({
            "role": role,
            "content": text
        })

    return temp_messages


# ---------------------------- Initialize Chat Session ----------------------------

# Import previously saved conversations
sync_existing_threads()


# Restore the active conversation
if "thread_id" not in st.session_state:

    requested_thread_id = st.query_params.get("thread_id")

    available_threads = get_chat_threads()

    available_ids = {
        thread_id for thread_id, _ in available_threads
    }

    if requested_thread_id in available_ids:

        active_thread_id = requested_thread_id

    elif available_threads:

        active_thread_id = available_threads[0][0]

    else:

        active_thread_id = generate_thread_id()
        create_chat(active_thread_id)

    st.session_state["thread_id"] = active_thread_id

    st.query_params["thread_id"] = active_thread_id

    touch_chat(active_thread_id)


# Ensure the active chat has metadata
create_chat(st.session_state["thread_id"])

st.query_params["thread_id"] = st.session_state["thread_id"]


# Restore message history after browser refresh
if "message_history" not in st.session_state:

    st.session_state["message_history"] = format_message_history(
        load_conversation(st.session_state["thread_id"])
    )


# ---------------------------- Sidebar To Store Conversations -------------------------------

def reset_chat():

    new_thread_id = generate_thread_id()

    create_chat(new_thread_id)

    st.session_state["thread_id"] = new_thread_id

    st.session_state["message_history"] = []

    st.query_params["thread_id"] = new_thread_id

    touch_chat(new_thread_id)


st.sidebar.title("Chat History")

if st.sidebar.button("New Chat"):
    reset_chat()
    # Rerun Streamlit to update the app interface
    st.rerun()


# ------- Show Chat History in Recently Accessed Order -------

def load_conversation(thread_id):
    """
    Get the saved state for the selected thread.
    """
    state = chatbot.get_state(
        config={
            "configurable": {
                "thread_id": thread_id
            }
        }
    )

    # Return saved messages, or an empty list if none are available
    return state.values.get("messages", [])


# ------- Show Chat History in Recently Accessed Order -------

for thread_id, chat_name in get_chat_threads():

    col1, col2 = st.sidebar.columns([4, 1])

    # Open conversation
    if col1.button(
        chat_name,
        key=f"open_{thread_id}",
        use_container_width=True
    ):

        st.session_state["thread_id"] = thread_id

        st.query_params["thread_id"] = thread_id

        # Update recently accessed order
        touch_chat(thread_id)

        messages = load_conversation(thread_id)

        st.session_state["message_history"] = (
            format_message_history(messages)
        )

        st.rerun()

    # Rename conversation
    with col2.popover("✏️"):

        new_name = st.text_input(
            "Rename Chat",
            value=chat_name,
            key=f"rename_{thread_id}"
        )

        if st.button("Save", key=f"save_{thread_id}"):

            if new_name.strip():

                rename_chat(thread_id, new_name.strip())

                st.rerun()

# ---------------------------------------- Main Chat Interface ----------------------------------------------

for message in st.session_state["message_history"]:

    with st.chat_message(message["role"]):

        st.markdown(
            message["content"],
            unsafe_allow_html=False
        )



# ---------------------------- Chat Input with Attachments ----------------------------

chat_prompt = st.chat_input(
    "Ask Me Anything",
    accept_file="multiple",
    file_type=["pdf", "txt", "docx"],
    key="main_chat_input"
)

if chat_prompt:

    user_text = chat_prompt.text.strip()
    uploaded_files = chat_prompt.files

    attachment_contexts = []
    attachment_names = []

    # Limit the total extracted context to avoid excessively large prompts
    MAX_ATTACHMENT_CHARS = 1000000
    remaining_chars = MAX_ATTACHMENT_CHARS

    # Extract uploaded files
    for uploaded_file in uploaded_files:

        try:
            extracted_content = extract_uploaded_file(uploaded_file)
            attachment_names.append(uploaded_file.name)

            if remaining_chars <= 0:

                st.warning(
                    "The attachment context limit was reached. "
                    "Some document contents were not included."
                )
                
                break

            if len(extracted_content) > remaining_chars:

                extracted_content = extracted_content[:remaining_chars]

                st.warning(
                    f"Content from {uploaded_file.name} was truncated "
                    "to fit the attachment context limit."
                )

            attachment_contexts.append(
                f"""
                DOCUMENT: {uploaded_file.name}

                {extracted_content}
                """
            )

            remaining_chars -= len(extracted_content)

        except Exception as error:

            st.error(
                f"Could not read {uploaded_file.name}: {error}"
            )

    # Require either a message or a successfully extracted file
    if not user_text and not attachment_contexts:
        st.warning("Enter a message or attach a readable document.")
        st.stop()

    if not user_text:

        user_text = (
            "Please analyze the attached document(s) "
            "and answer using their contents."
        )

    # Create attachment context for LangGraph
    attached_context = "\n\n".join(attachment_contexts)

    # Preserve filenames and extracted text in the checkpointed message
    user_message = HumanMessage(
        content=user_text,
        additional_kwargs={
            "attached_file_names": attachment_names,
            "attached_file_context": attached_context
        }
    )

    # Display the user message
    display_message = user_text

    if attachment_names:

        display_message += (
            "\n\n**Attachments:** "
            + ", ".join(f"📎 {name}" for name in attachment_names)
        )

    st.session_state["message_history"].append({
        "role": "user",
        "content": display_message
    })

    with st.chat_message("user"):
        st.markdown(
            display_message,
            unsafe_allow_html=False
        )

    # Pass the current thread ID to LangGraph
    CONFIG = {
        "configurable": {
            "thread_id": st.session_state["thread_id"]
        }
    }

    def ai_only_stream(progress):
        tools_used = False

        for stream_mode, chunk in chatbot.stream(
            {
                "messages": [
                    user_message
                ]
            },
            config=CONFIG,
            stream_mode=["messages", "updates"]
        ):

            # 1. Stream LLM response tokens

            if stream_mode == "messages":
                message_chunk, metadata = chunk

                # Only display responses generated by the chat node
                if metadata.get("langgraph_node") != "chat_node":
                    continue

                # Do not display tool execution messages
                if not isinstance(message_chunk, AIMessage):
                    continue

                text = extract_text(message_chunk.content)

                if text:
                    yield text

            # 2. Monitor LangGraph execution updates

            elif stream_mode == "updates":
                for node_name, node_update in chunk.items():
                    messages = node_update.get("messages", [])

                    # Chat Node: Detect tool selection
                    if node_name == "chat_node":
                        for message in messages:
                            if isinstance(message, AIMessage):
                                for tool_call in message.tool_calls:
                                    tools_used = True

                                    tool_name = tool_call["name"]
                                    tool_args = tool_call.get("args", {})

                                    display_name = get_tool_display_name(
                                        tool_name
                                    )

                                    progress.update(
                                        label=f"Using {display_name}...",
                                        state="running",
                                        expanded=True
                                    )

                                    progress.write(
                                        f"**Tool selected:** {display_name}"
                                    )

                                    # Display the tool input
                                    if isinstance(tool_args, dict):

                                        if tool_name == "rag_tool":

                                            progress.write(
                                                f"**Document query:** {tool_args.get('query', '')}"
                                            )

                                        elif "query" in tool_args:

                                            progress.write(
                                                f"**Search query:** {tool_args['query']}"
                                            )

                                        elif "expression" in tool_args:
                                            progress.write(
                                                f"**Expression:** "
                                                f"`{tool_args['expression']}`"
                                            )

                                        elif "symbol" in tool_args:
                                            progress.write(
                                                f"**Stock symbol:** "
                                                f"`{tool_args['symbol']}`"
                                            )

                                        elif "location" in tool_args:
                                            progress.write(
                                                f"**Location:** "
                                                f"{tool_args['location']}"
                                            )

                    # Tool Node: Detect tool completion
                    elif node_name == "tools":
                        for message in messages:
                            if isinstance(message, ToolMessage):
                                tool_name = message.name or "Unknown Tool"

                                display_name = get_tool_display_name(
                                    tool_name
                                )

                                progress.write(
                                    f"<icon_placeholder>"
                                ) if False else None

                                progress.write(
                                    f"**Completed:** {display_name}"
                                )

                                # Display websites returned by Tavily
                                if (
                                    "tavily" in tool_name.lower()
                                    or "search" in tool_name.lower()
                                ):

                                    display_tavily_sources(
                                        progress,
                                        message
                                    )

                                elif tool_name == "rag_tool":
                                    display_rag_sources(
                                        progress,
                                        message
                                    )

    with st.chat_message("assistant"):

        progress = st.status(
            "Thinking...",
            expanded=True
        )

        try:

            # Collect the complete response
            response_parts = []

            for text_chunk in ai_only_stream(progress):
                response_parts.append(text_chunk)

            ai_message = "".join(response_parts).strip()

            # Mark execution as complete
            progress.update(
                label="Response generated",
                state="complete",
                expanded=False
            )

            # Render the completed Markdown response
            if ai_message:

                st.markdown(
                    ai_message,
                    unsafe_allow_html=False
                )

            else:

                st.warning("No response was generated.")

        except Exception:

            progress.update(
                label="Something went wrong",
                state="error",
                expanded=True
            )

            raise

    # Save the complete assistant response in Streamlit session state
    st.session_state["message_history"].append({
        "role": "assistant",
        "content": ai_message
    })

    # Update recently accessed order
    touch_chat(st.session_state["thread_id"])

    st.rerun()


