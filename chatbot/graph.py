import sqlite3
from typing import Any, Dict, List, Literal, Optional

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

from chatbot.config import DATABASE_PATH, LLM_MODEL
from chatbot.prompts.system_prompt import SYSTEM_PROMPT
from chatbot.services.time_context import get_current_datetime_context
from chatbot.state import ChatState
from chatbot.tools import tools as native_tools


# ------ LLM Configuration ------

llm = ChatGoogleGenerativeAI(
    model=LLM_MODEL,
)


# ------ SQLite Checkpointer ------

connection = sqlite3.connect(
    database=str(DATABASE_PATH),
    check_same_thread=False,
)

checkpoint = SqliteSaver(connection)


def _format_messages_for_llm(state: ChatState):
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
                "",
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

    return messages


def _make_chat_node(bound_llm):
    def chat_node(state: ChatState):
        messages = _format_messages_for_llm(state)
        response = bound_llm.invoke(messages)
        return {"messages": [response]}

    return chat_node


def _make_route_after_chat(sensitive_map: Dict[str, Dict[str, Any]]):
    def route_after_chat(state: ChatState) -> Literal["hitl_gate", "tools", "__end__"]:
        last = state["messages"][-1] if state["messages"] else None
        if not isinstance(last, AIMessage):
            return END
        tool_calls = getattr(last, "tool_calls", None) or []
        if not tool_calls:
            return END
        for tc in tool_calls:
            if tc.get("name") in sensitive_map:
                return "hitl_gate"
        return "tools"

    return route_after_chat


def _make_hitl_gate(sensitive_map: Dict[str, Dict[str, Any]]):
    def hitl_gate(state: ChatState) -> Command[Literal["tools", "chat_node"]]:
        last = state["messages"][-1] if state["messages"] else None
        tool_calls = getattr(last, "tool_calls", None) or []
        pending_actions = []

        for tc in tool_calls:
            name = tc.get("name", "")
            meta = sensitive_map.get(name)
            if meta:
                pending_actions.append(
                    {
                        "tool_call_id": tc.get("id", ""),
                        "name": name,
                        "mcp_tool_name": meta.get("mcp_tool_name", name),
                        "mcp_server_name": meta.get("mcp_server_name", "MCP Server"),
                        "args": tc.get("args", {}) or {},
                        "reason": "This external MCP action may modify data, delete items, or trigger a side effect.",
                    }
                )

        if not pending_actions:
            return Command(goto="tools")

        decision_payload = interrupt(
            {
                "kind": "mcp_hitl_approval",
                "actions": pending_actions,
            }
        )

        decision = "deny"
        note = ""
        if isinstance(decision_payload, dict):
            decision = str(decision_payload.get("decision", "deny")).lower()
            note = str(decision_payload.get("reason", "")).strip()
        elif isinstance(decision_payload, str):
            decision = decision_payload.lower()

        if decision == "approve":
            return Command(goto="tools")

        # User denied — return ToolMessages for ALL tool calls in this turn so
        # Gemini/LangGraph message history remains strictly balanced.
        denial_suffix = f" Reason: {note}" if note else ""
        refusal_messages = [
            ToolMessage(
                content=(
                    f"[HITL_DENIED] The user declined to execute '{tc.get('name', 'tool')}'. "
                    f"Do not retry it automatically.{denial_suffix}"
                ),
                tool_call_id=tc.get("id", ""),
                name=tc.get("name", "tool"),
            )
            for tc in tool_calls
        ]
        return Command(update={"messages": refusal_messages}, goto="chat_node")

    return hitl_gate


def build_agent_graph(mcp_tools: Optional[List[Any]] = None):
    """Compile the LangGraph agent with native tools + dynamic MCP tools + HITL gate."""
    extra = list(mcp_tools or [])
    all_tools = list(native_tools) + extra

    sensitive_map: Dict[str, Dict[str, Any]] = {}
    for t in extra:
        meta = getattr(t, "metadata", None) or {}
        if meta.get("sensitive"):
            sensitive_map[t.name] = meta

    bound_llm = llm.bind_tools(tools=all_tools)
    tool_node = ToolNode(all_tools)

    builder = StateGraph(ChatState)
    builder.add_node("chat_node", _make_chat_node(bound_llm))
    builder.add_node("hitl_gate", _make_hitl_gate(sensitive_map))
    builder.add_node("tools", tool_node)

    builder.add_edge(START, "chat_node")
    builder.add_conditional_edges(
        "chat_node",
        _make_route_after_chat(sensitive_map),
        {
            "hitl_gate": "hitl_gate",
            "tools": "tools",
            END: END,
        },
    )
    builder.add_edge("tools", "chat_node")

    return builder.compile(checkpointer=checkpoint)


# Default backward-compatible graph (native tools only, zero MCP overhead)
chatbot = build_agent_graph()


# Conversation Thread Management

def get_all_threads():
    all_threads = []
    seen_threads = set()

    for ckpt in checkpoint.list(None):
        thread_id = ckpt.config["configurable"]["thread_id"]
        if thread_id not in seen_threads:
            seen_threads.add(thread_id)
            all_threads.append(thread_id)

    return all_threads



