from langchain_core.messages import (
    AIMessage,
    ToolMessage,
)

from chatbot.graph import chatbot
from chatbot.services.conversation import extract_text

from chatbot.ui.tool_display import (
    get_tool_display_name,
    display_tavily_sources,
    display_rag_sources,
)


def stream_ai_response(progress, user_message, thread_id):
    """
    Stream AI-generated tokens while monitoring
    LangGraph node updates and tool execution.
    """

    config = {
        "configurable": {
            "thread_id": thread_id,
        }
    }

    for stream_mode, chunk in chatbot.stream(
        {
            "messages": [
                user_message,
            ]
        },
        config=config,
        stream_mode=["messages", "updates"],
    ):

        # --------------------------------------------------
        # 1. Stream LLM Response Tokens
        # --------------------------------------------------

        if stream_mode == "messages":

            message_chunk, metadata = chunk

            # Only display responses from the chat node.
            if metadata.get("langgraph_node") != "chat_node":
                continue

            # Do not display tool execution messages.
            if not isinstance(message_chunk, AIMessage):
                continue

            text = extract_text(message_chunk.content)

            if text:
                yield text

        # --------------------------------------------------
        # 2. Monitor LangGraph Updates
        # --------------------------------------------------

        elif stream_mode == "updates":

            for node_name, node_update in chunk.items():

                messages = node_update.get("messages", [])

                # --------------------------------------------------
                # Chat Node: Detect Tool Selection
                # --------------------------------------------------

                if node_name == "chat_node":

                    for message in messages:

                        if isinstance(message, AIMessage):

                            for tool_call in message.tool_calls:

                                tool_name = tool_call["name"]

                                tool_args = tool_call.get(
                                    "args",
                                    {},
                                )

                                display_name = (
                                    get_tool_display_name(tool_name)
                                )

                                progress.update(
                                    label=f"Using {display_name}...",
                                    state="running",
                                    expanded=True,
                                )

                                progress.write(
                                    f"**Tool selected:** {display_name}"
                                )

                                if isinstance(tool_args, dict):

                                    if tool_name == "rag_tool":

                                        progress.write(
                                            "**Document query:** "
                                            f"{tool_args.get('query', '')}"
                                        )

                                    elif "query" in tool_args:

                                        progress.write(
                                            "**Search query:** "
                                            f"{tool_args['query']}"
                                        )

                                    elif "expression" in tool_args:

                                        progress.write(
                                            "**Expression:** "
                                            f"`{tool_args['expression']}`"
                                        )

                                    elif "symbol" in tool_args:

                                        progress.write(
                                            "**Stock symbol:** "
                                            f"`{tool_args['symbol']}`"
                                        )

                                    elif "location" in tool_args:

                                        progress.write(
                                            "**Location:** "
                                            f"{tool_args['location']}"
                                        )

                # --------------------------------------------------
                # Tool Node: Detect Tool Completion
                # --------------------------------------------------

                elif node_name == "tools":

                    for message in messages:

                        if isinstance(message, ToolMessage):

                            tool_name = (
                                message.name or "Unknown Tool"
                            )

                            display_name = (
                                get_tool_display_name(tool_name)
                            )

                            progress.write(
                                f"**Completed:** {display_name}"
                            )

                            # Display Tavily search sources.
                            if (
                                "tavily" in tool_name.lower()
                                or "search" in tool_name.lower()
                            ):

                                display_tavily_sources(
                                    progress,
                                    message,
                                )

                            # Display RAG sources.
                            elif tool_name == "rag_tool":

                                display_rag_sources(
                                    progress,
                                    message,
                                )