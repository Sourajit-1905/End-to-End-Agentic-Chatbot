import streamlit as st

from langchain_core.messages import HumanMessage

from chatbot.services.document_parser import extract_uploaded_file
from chatbot.services.chat_metadata import touch_chat

from chatbot.ui.streaming import stream_ai_response


MAX_ATTACHMENT_CHARS = 1000000


def render_chat_history():
    """Render previously saved messages."""

    for message in st.session_state["message_history"]:

        with st.chat_message(message["role"]):

            st.markdown(
                message["content"],
                unsafe_allow_html=False,
            )


def handle_chat_input():

    chat_prompt = st.chat_input(
        "Ask Me Anything",
        accept_file="multiple",
        file_type=["pdf", "txt", "docx"],
        key="main_chat_input",
    )

    if not chat_prompt:
        return

    user_text = chat_prompt.text.strip()

    uploaded_files = chat_prompt.files

    attachment_contexts = []
    attachment_names = []

    remaining_chars = MAX_ATTACHMENT_CHARS

    # --------------------------------------------------
    # Extract Uploaded Documents
    # --------------------------------------------------

    for uploaded_file in uploaded_files:

        try:

            extracted_content = extract_uploaded_file(
                uploaded_file
            )

            attachment_names.append(uploaded_file.name)

            if remaining_chars <= 0:

                st.warning(
                    "The attachment context limit was reached. "
                    "Some document contents were not included."
                )

                break

            if len(extracted_content) > remaining_chars:

                extracted_content = extracted_content[
                    :remaining_chars
                ]

                st.warning(
                    f"Content from {uploaded_file.name} was "
                    "truncated to fit the attachment context limit."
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

    # --------------------------------------------------
    # Validate User Input
    # --------------------------------------------------

    if not user_text and not attachment_contexts:

        st.warning(
            "Enter a message or attach a readable document."
        )

        st.stop()

    if not user_text:

        user_text = (
            "Please analyze the attached document(s) "
            "and answer using their contents."
        )

    attached_context = "\n\n".join(
        attachment_contexts
    )

    # --------------------------------------------------
    # Create Human Message
    # --------------------------------------------------

    user_message = HumanMessage(
        content=user_text,
        additional_kwargs={
            "attached_file_names": attachment_names,
            "attached_file_context": attached_context,
        },
    )

    # --------------------------------------------------
    # Display User Message
    # --------------------------------------------------

    display_message = user_text

    if attachment_names:

        display_message += (
            "\n\n**Attachments:** "
            + ", ".join(
                f"📎 {name}"
                for name in attachment_names
            )
        )

    st.session_state["message_history"].append({
        "role": "user",
        "content": display_message,
    })

    with st.chat_message("user"):

        st.markdown(
            display_message,
            unsafe_allow_html=False,
        )

    # --------------------------------------------------
    # Generate AI Response
    # --------------------------------------------------

    with st.chat_message("assistant"):

        progress = st.status(
            "Thinking...",
            expanded=True,
        )

        try:

            response_parts = []

            for text_chunk in stream_ai_response(
                progress=progress,
                user_message=user_message,
                thread_id=st.session_state["thread_id"],
            ):

                response_parts.append(text_chunk)

            ai_message = "".join(
                response_parts
            ).strip()

            progress.update(
                label="Response generated",
                state="complete",
                expanded=False,
            )

            if ai_message:

                st.markdown(
                    ai_message,
                    unsafe_allow_html=False,
                )

            else:

                st.warning(
                    "No response was generated."
                )

        except Exception:

            progress.update(
                label="Something went wrong",
                state="error",
                expanded=True,
            )

            raise

    # --------------------------------------------------
    # Update Session State
    # --------------------------------------------------

    st.session_state["message_history"].append({
        "role": "assistant",
        "content": ai_message,
    })

    # Update recently accessed order.
    touch_chat(
        st.session_state["thread_id"]
    )

    st.rerun()