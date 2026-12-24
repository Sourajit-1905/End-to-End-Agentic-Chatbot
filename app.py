from chatBot_backend import chatbot, get_all_threads
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage

import streamlit as st
import uuid


# -------- Header of the ChatBot --------
st.title("End-to-End Agentic Chatbot with LangGraph")


def generate_thread_id():
    """
    Generates a new Thread ID. It generates a unique ID each time.
    """
    return str(uuid.uuid4())


def add_thread(thread_id):
    """
    Adds a new Thread ID to the conversation list.
    """
    if thread_id not in st.session_state["chat_threads"]:
        st.session_state["chat_threads"].append(thread_id)

        st.session_state["chat_names"][thread_id] = (
            f"Chat {st.session_state['chat_counter']}"
        )

        st.session_state["chat_counter"] += 1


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


# Create an empty Message History list in Session State
if "message_history" not in st.session_state:
    st.session_state["message_history"] = []

# Create a thread ID when the app runs for the first time
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = generate_thread_id()

# Create an empty Chat Threads list in Session State
if "chat_threads" not in st.session_state:
    st.session_state["chat_threads"] = get_all_threads()

# Store chat names
if "chat_names" not in st.session_state:
    st.session_state["chat_names"] = {}

    # Assign names to previously saved chats
    for i, thread_id in enumerate(st.session_state["chat_threads"], start=1):
        st.session_state["chat_names"][thread_id] = f"Chat {i}"

# Store the chat counter
if "chat_counter" not in st.session_state:
    st.session_state["chat_counter"] = len(st.session_state["chat_threads"]) + 1

# Add the current thread to the conversation list
add_thread(st.session_state["thread_id"])


# ---------------------------- Sidebar To Store Conversations -------------------------------

def reset_chat():
    """
    Creates a new chat with a unique thread.
    """
    # Generate and assign a new thread_id
    st.session_state["thread_id"] = generate_thread_id()
    add_thread(st.session_state["thread_id"])

    # Clear the current UI
    st.session_state["message_history"] = []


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


for thread_id in st.session_state["chat_threads"][::-1]:

    col1, col2 = st.sidebar.columns([4, 1])

    # Create a button for each conversation
    if col1.button(
        st.session_state["chat_names"][thread_id],
        key=thread_id,
        use_container_width=True
    ):

        # Set the selected thread as the current thread
        st.session_state["thread_id"] = thread_id

        # Move the selected conversation to the top
        st.session_state["chat_threads"].remove(thread_id)
        st.session_state["chat_threads"].append(thread_id)

        # Load the messages saved under the selected thread
        messages = load_conversation(thread_id)

        temp_messages = []

        for message in messages:

            if isinstance(message, HumanMessage):
                role = "user"

            elif isinstance(message, AIMessage):
                role = "assistant"

            else:
                continue

            text = extract_text(message.content)

            if not text:
                continue

            temp_messages.append({
                "role": role,
                "content": text
            })

        # Replace the current UI history
        st.session_state["message_history"] = temp_messages

        st.rerun()

    # Rename the conversation
    with col2.popover("✏️"):

        new_name = st.text_input(
            "Rename Chat",
            value=st.session_state["chat_names"][thread_id],
            key=f"rename_{thread_id}"
        )

        if st.button("Save", key=f"save_{thread_id}"):

            if new_name.strip():
                st.session_state["chat_names"][thread_id] = new_name.strip()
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



