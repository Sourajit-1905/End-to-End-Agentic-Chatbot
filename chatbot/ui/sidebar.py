import streamlit as st

from chatbot.services.chat_metadata import (
    generate_thread_id,
    create_chat,
    get_chat_threads,
    touch_chat,
    rename_chat,
    delete_chat_metadata,
)

from chatbot.services.conversation import (
    load_conversation,
    format_message_history,
    delete_conversation_checkpoint,
)


def reset_chat():
    new_thread_id = generate_thread_id()
    create_chat(new_thread_id)

    st.session_state["thread_id"] = new_thread_id
    st.session_state["message_history"] = []
    st.query_params["thread_id"] = new_thread_id

    touch_chat(new_thread_id)


def delete_chat(thread_id):
    """
    Delete a conversation from both:
    1. LangGraph checkpoint storage.
    2. Chat metadata database.

    If the deleted chat is active, open another
    existing conversation or create a new one.
    """

    # Delete actual LangGraph conversation data.
    delete_conversation_checkpoint(thread_id)

    # Delete chat metadata.
    delete_chat_metadata(thread_id)

    # Check whether the deleted conversation was active.
    if st.session_state["thread_id"] == thread_id:
        remaining_threads = get_chat_threads()

        if remaining_threads:

            # Open the most recently accessed conversation.
            new_thread_id = remaining_threads[0][0]

            st.session_state["thread_id"] = new_thread_id
            st.query_params["thread_id"] = new_thread_id

            touch_chat(new_thread_id)
            messages = load_conversation(new_thread_id)

            st.session_state["message_history"] = (
                format_message_history(messages)
            )

        else:
            # No conversations remain.
            # Automatically create a fresh conversation.
            reset_chat()


def render_sidebar():
    st.sidebar.title("Chat History")

    # New Chat
    if st.sidebar.button(
        "New Chat",
        use_container_width=True,
    ):
        reset_chat()
        st.rerun()

    # Existing Conversations

    for thread_id, chat_name in get_chat_threads():
        col1, col2, col3 = st.sidebar.columns(
            [4, 1, 1]
        )

        # Open Conversation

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

        # Rename Conversation

        with col2.popover(
                "✏️",
                key=f"rename_popover_{thread_id}",
            ):
            new_name = st.text_input(
                "Rename Chat",
                value=chat_name,
                key=f"rename_{thread_id}",
            )

            if st.button(
                "Save",
                key=f"save_{thread_id}",
                use_container_width=True,
            ):
                if new_name.strip():

                    rename_chat(
                        thread_id,
                        new_name.strip(),
                    )

                    st.rerun()

        # Delete Conversation

        with col3.popover("🗑️", key=f"delete_popover_{thread_id}",):
            st.warning(f"Delete **{chat_name}** permanently?")

            st.caption(
                "This will remove the conversation "
                "and its saved history."
            )

            if st.button(
                "Delete",
                key=f"delete_{thread_id}",
                type="primary",
                use_container_width=True,
            ):

                try:
                    delete_chat(thread_id)
                    st.rerun()

                except Exception as error:
                    st.error(f"Could not delete conversation: {error}")







