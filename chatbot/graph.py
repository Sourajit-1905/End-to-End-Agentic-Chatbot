import sqlite3
from chatbot.services.time_context import get_current_datetime_context
from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
)

from langchain_google_genai import ChatGoogleGenerativeAI

from langgraph.graph import (
    StateGraph,
    START,
)

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.prebuilt import ToolNode, tools_condition

from chatbot.config import DATABASE_PATH, LLM_MODEL
from chatbot.state import ChatState
from chatbot.tools import tools
from chatbot.prompts.system_prompt import SYSTEM_PROMPT


# ------ LLM Configuration ----

llm = ChatGoogleGenerativeAI(
    model=LLM_MODEL,
)

llm_with_tools = llm.bind_tools(tools=tools)


# ------Chat Node------

def chat_node(state: ChatState):

    messages = [
        SystemMessage(
            content=(
                SYSTEM_PROMPT
                + "\n\n"
                + get_current_datetime_context()
            )
        )
    ]

    for message in state["messages"]:

        if isinstance(message, HumanMessage):

            attached_context = message.additional_kwargs.get(
                "attached_file_context",
                ""
            )

            if attached_context:

                messages.append(
                    HumanMessage(
                        content=(
                            "The user has attached the following "
                            "documents as reference material.\n\n"
                            "DOCUMENT CONTENT:\n"
                            f"{attached_context}\n\n"
                            "USER QUESTION:\n"
                            f"{message.content}"
                        )
                    )
                )

                continue

        messages.append(message)

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response]
    }


# --------------------------------------------------
# SQLite Checkpointer
# --------------------------------------------------

connection = sqlite3.connect(
    database=str(DATABASE_PATH),
    check_same_thread=False,
)

checkpoint = SqliteSaver(connection)


# --------------------------------------------------
# Tool Node
# --------------------------------------------------

tool_node = ToolNode(tools)


# --------------------------------------------------
# Build LangGraph
# --------------------------------------------------

graph = StateGraph(ChatState)

graph.add_node("chat_node", chat_node)
graph.add_node("tools", tool_node)

graph.add_edge(START, "chat_node")

graph.add_conditional_edges(
    "chat_node",
    tools_condition,
)

graph.add_edge(
    "tools",
    "chat_node",
)


# --------------------------------------------------
# Compile Graph
# --------------------------------------------------

chatbot = graph.compile(
    checkpointer=checkpoint
)


# --------------------------------------------------
# Conversation Thread Management
# --------------------------------------------------

def get_all_threads():

    all_threads = []
    seen_threads = set()

    for ckpt in checkpoint.list(None):

        thread_id = (
            ckpt.config["configurable"]["thread_id"]
        )

        if thread_id not in seen_threads:

            seen_threads.add(thread_id)
            all_threads.append(thread_id)

    return all_threads