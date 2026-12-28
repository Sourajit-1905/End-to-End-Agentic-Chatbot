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

BRAND_LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" '
    'viewBox="0 0 32 32" fill="none" aria-hidden="true">'
    '<circle cx="16" cy="8" r="2.6" fill="currentColor"/>'
    '<circle cx="8" cy="23" r="2.6" fill="currentColor" fill-opacity="0.88"/>'
    '<circle cx="24" cy="23" r="2.6" fill="currentColor" fill-opacity="0.88"/>'
    '<path d="M16 10.6L9.4 20.8M16 10.6L22.6 20.8M10.6 23H21.4" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    '</svg>'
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
    Delete both LangGraph checkpoints and chat metadata.

    If the active conversation is deleted, switch to another
    conversation or create a new one.
    """

    delete_conversation_checkpoint(thread_id)

    delete_chat_metadata(thread_id)

    if st.session_state["thread_id"] == thread_id:
        remaining_threads = get_chat_threads()
        if remaining_threads:
            new_thread_id = remaining_threads[0][0]

            st.session_state["thread_id"] = new_thread_id
            st.query_params["thread_id"] = new_thread_id

            touch_chat(new_thread_id)

            messages = load_conversation(new_thread_id)
            st.session_state["message_history"] = (
                format_message_history(messages)
            )

        else:
            reset_chat()


def render_sidebar():

    # BRANDING
    brand_html = (
        '<div class="sidebar-brand">'
        f'<div class="sidebar-brand-mark">{BRAND_LOGO_SVG}</div>'
        '<div class="sidebar-brand-text">'
        '<div class="sidebar-brand-name">Agentic AI</div>'
        '<div class="sidebar-brand-caption">INTELLIGENT WORKSPACE</div>'
        '</div>'
        '</div>'
        '<div class="sidebar-section-label">Conversations</div>'
    )

    st.sidebar.markdown(brand_html, unsafe_allow_html=True)

    # NEW CHAT
    if st.sidebar.button(
        "New conversation",
        icon=":material/add:",
        key="new_chat_button",
        type="primary",
        use_container_width=True,
    ):

        reset_chat()
        st.rerun()

    st.sidebar.markdown(
        '<div class="sidebar-section-label">Your History</div>',
        unsafe_allow_html=True,
    )

    # EXISTING CONVERSATIONS

    for thread_id, chat_name in get_chat_threads():

        col1, col2, col3 = st.sidebar.columns(
            [5, 1, 1],
            gap="small",
        )

        is_active = (
            st.session_state["thread_id"] == thread_id
        )

        # OPEN CONVERSATION

        chat_icon = (
            ":material/chat_bubble:"
            if is_active
            else ":material/chat_bubble_outline:"
        )

        if col1.button(
            chat_name,
            icon=chat_icon,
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

        # RENAME CONVERSATION
        with col2.popover(
            "",
            icon=":material/edit:",
            key=f"rename_popover_{thread_id}",
            help="Rename conversation",
        ):

            st.markdown("**Rename conversation**")

            new_name = st.text_input(
                "Conversation name",
                value=chat_name,
                key=f"rename_{thread_id}",
                label_visibility="collapsed",
                placeholder="Enter a new name",
            )

            if st.button(
                "Save changes",
                key=f"save_{thread_id}",
                use_container_width=True,
            ):

                if new_name.strip():

                    rename_chat(
                        thread_id,
                        new_name.strip(),
                    )

                    st.rerun()

        # DELETE CONVERSATION
        with col3.popover(
            "",
            icon=":material/delete_outline:",
            key=f"delete_popover_{thread_id}",
            help="Delete conversation",
        ):

            st.markdown("**Delete conversation?**")

            st.caption(
                f'"{chat_name}" and its saved history '
                "will be permanently removed."
            )

            if st.button(
                "Delete conversation",
                key=f"delete_{thread_id}",
                type="primary",
                use_container_width=True,
            ):

                try:

                    delete_chat(thread_id)

                    st.rerun()

                except Exception as error:

                    st.error(
                        f"Could not delete conversation: {error}"
                    )

    # SIDEBAR FOOTER
    st.sidebar.divider()

    footer_html = (
        '<div class="sidebar-footer">'
        'Conversations are saved automatically.<br>'
        'Powered by LangGraph and Gemini.'
        '</div>'
    )

    st.sidebar.markdown(footer_html, unsafe_allow_html=True)


