from langchain_core.messages import (
    HumanMessage,
    AIMessage,
)

from chatbot.graph import chatbot, checkpoint


def extract_text(content):
    """
    Extract plain text from a string or a list of content blocks.
    """

    if isinstance(content, list):
        return "".join(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
        )

    return content


def load_conversation(thread_id):
    """Load saved messages for a particular thread."""

    state = chatbot.get_state(
        config={
            "configurable": {
                "thread_id": thread_id,
            }
        }
    )

    return state.values.get("messages", [])


def format_message_history(messages):
    formatted_messages = []

    for message in messages:
        if isinstance(message, HumanMessage): role = "user"

        elif isinstance(message, AIMessage): role = "assistant"

        else: continue

        text = extract_text(message.content)

        if not text:
            continue

        # Restore attachment filenames in chat history.
        if role == "user":
            file_names = message.additional_kwargs.get(
                "attached_file_names",
                [],
            )

            if file_names:
                text += (
                    "\n\n**Attachments:** "
                    + ", ".join(
                        f"📎 {name}"
                        for name in file_names
                    )
                )

        formatted_messages.append({
            "role": role,
            "content": text,
        })

    return formatted_messages

def delete_conversation_checkpoint(thread_id):
    """
    Permanently delete all LangGraph checkpoints
    associated with a conversation.
    """

    delete_method = getattr(
        checkpoint,
        "delete_thread",
        None,
    )

    if not callable(delete_method):
        raise RuntimeError(
            "Your installed LangGraph SQLite checkpointer "
            "does not support delete_thread(). "
            "Update langgraph-checkpoint-sqlite."
        )

    delete_method(thread_id)

    