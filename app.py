from chatBot_backend import chatbot, get_all_threads
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage

import streamlit as st
import uuid

import sqlite3
import time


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

        if isinstance(message, HumanMessage):
            role = "user"

        elif isinstance(message, AIMessage):
            role = "assistant"

        else:
            continue

        text = extract_text(message.content)

        if text:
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
        st.markdown(message["content"])


user_input = st.chat_input("Ask Me Anything")

if user_input:

    # Save the user's message in Streamlit session state
    st.session_state["message_history"].append({
        "role": "user",
        "content": user_input
    })

    # Display the user's message in the chat interface
    with st.chat_message("user"):
        st.markdown(user_input)

    # Pass the current thread ID to LangGraph
    # LangGraph uses this ID to save and retrieve conversation memory
    CONFIG = {
        "configurable": {
            "thread_id": st.session_state["thread_id"]
        }
    }

    # Helper to stream only clean text from AI message chunks
    def ai_only_stream():
        for message_chunk, metadata in chatbot.stream(
            {
                # Send the latest user message to the chatbot
                "messages": [
                    HumanMessage(content=user_input)
                ]
            },
            # Use the current conversation thread
            config=CONFIG,
            # Stream individual message chunks
            stream_mode="messages"
        ):
            # Display only AI messages (skips tool and user messages)
            if isinstance(message_chunk, AIMessage):
                text = extract_text(message_chunk.content)
                if text:
                    yield text

    # Create the assistant chat-message container
    with st.chat_message("assistant"):
        # Stream the assistant response token by token
        ai_message = st.write_stream(ai_only_stream())

    # Save the complete assistant response in Streamlit session state
    st.session_state["message_history"].append({
        "role": "assistant",
        "content": ai_message
    })

    # Update recently accessed order
    touch_chat(st.session_state["thread_id"])

    st.rerun()


