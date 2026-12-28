import streamlit as st

from chatbot.graph import get_all_threads
from chatbot.services.chat_metadata import (
    initialize_metadata_db,
    sync_existing_threads,
    get_chat_threads,
    create_chat,
    touch_chat,
    generate_thread_id,
)
from chatbot.services.conversation import (
    load_conversation,
    format_message_history,
)
from chatbot.ui.sidebar import render_sidebar
from chatbot.ui.chat_interface import (
    render_chat_history,
    handle_chat_input,
)


def initialize_session():
    """Initialize or restore the active conversation."""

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

    # Ensure the active chat has metadata.
    create_chat(st.session_state["thread_id"])

    st.query_params["thread_id"] = st.session_state["thread_id"]

    # Restore conversation history after a browser refresh.
    if "message_history" not in st.session_state:
        messages = load_conversation(
            st.session_state["thread_id"]
        )

        st.session_state["message_history"] = (
            format_message_history(messages)
        )


def main():
    st.set_page_config(
        page_title="Agentic Chatbot",
        page_icon="🤖",
        layout="wide",
    )

    initialize_metadata_db()

    # Import previously saved LangGraph conversations.
    sync_existing_threads(get_all_threads())

    initialize_session()

    st.title("End-to-End Agentic Chatbot with LangGraph")

    render_sidebar()

    render_chat_history()

    handle_chat_input()


if __name__ == "__main__":
    main()

