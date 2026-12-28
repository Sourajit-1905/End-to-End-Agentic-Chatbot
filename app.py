from pathlib import Path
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
from chatbot.ui.styles import inject_custom_css
from chatbot.ui.header import (
    render_workspace_header,
    render_welcome_state,
)
from chatbot.ui.sidebar import render_sidebar
from chatbot.ui.chat_interface import (
    render_chat_history,
    handle_chat_input,
)




LOGO_PATH = Path(__file__).parent / "chatbot" / "ui" / "assets" / "logo.svg"


def initialize_session():
    """Initialize or restore the active conversation."""

    if "thread_id" not in st.session_state:
        requested_thread_id = st.query_params.get("thread_id")
        available_threads = get_chat_threads()
        available_ids = {
            thread_id
            for thread_id, _ in available_threads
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

    create_chat(st.session_state["thread_id"])
    st.query_params["thread_id"] = st.session_state["thread_id"]

    if "message_history" not in st.session_state:
        messages = load_conversation(
            st.session_state["thread_id"]
        )
        st.session_state["message_history"] = (
            format_message_history(messages)
        )


def main():

    page_icon = str(LOGO_PATH) if LOGO_PATH.exists() else ":material/hub:"

    st.set_page_config(
        page_title="Agentic Chatbot",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Apply the visual theme.
    inject_custom_css()

    # Initialize persistence.
    initialize_metadata_db()

    sync_existing_threads(get_all_threads())

    # Restore the current conversation.
    initialize_session()

    # Render sidebar.
    render_sidebar()

    # Render main application header.
    render_workspace_header()

    # Welcome screen for empty conversations.
    if not st.session_state["message_history"]:

        render_welcome_state()

    # Existing conversation messages.
    render_chat_history()

    # Main chat input and response generation.
    handle_chat_input()


if __name__ == "__main__":
    main()