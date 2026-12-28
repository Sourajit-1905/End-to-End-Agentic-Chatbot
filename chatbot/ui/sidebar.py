import streamlit as st

from chatbot.services.chat_metadata import (
    generate_thread_id,
    create_chat,
    get_chat_threads,
    touch_chat,
    rename_chat,
)

from chatbot.services.conversation import (
    load_conversation,
    format_message_history,
)


def reset_chat():

    new_thread_id = generate_thread_id()

    create_chat(new_thread_id)

    st.session_state["thread_id"] = new_thread_id

    st.session_state["message_history"] = []

    st.query_params["thread_id"] = new_thread_id

    touch_chat(new_thread_id)


def render_sidebar():

    st.sidebar.title("Chat History")

    # --------------------------------------------------
    # New Chat
    # --------------------------------------------------

    if st.sidebar.button("New Chat"):

        reset_chat()

        st.rerun()

    # --------------------------------------------------
    # Existing Conversations
    # --------------------------------------------------

    for thread_id, chat_name in get_chat_threads():

        col1, col2 = st.sidebar.columns([4, 1])

        # Open conversation.
        if col1.button(
            chat_name,
            key=f"open_{thread_id}",
            use_container_width=True,
        ):

            st.session_state["thread_id"] = thread_id

            st.query_params["thread_id"] = thread_id

            touch_chat(thread_id)

            messages = load_conversation(thread_id)

            st.session_state["message_history"] = (
                format_message_history(messages)
            )

            st.rerun()

        # Rename conversation.
        with col2.popover("✏️"):

            new_name = st.text_input(
                "Rename Chat",
                value=chat_name,
                key=f"rename_{thread_id}",
            )

            if st.button(
                "Save",
                key=f"save_{thread_id}",
            ):

                if new_name.strip():

                    rename_chat(
                        thread_id,
                        new_name.strip(),
                    )

                    st.rerun()