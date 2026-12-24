from langgraph.graph import StateGraph, START, END

from typing import TypedDict, Annotated
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_core.messages import HumanMessage, BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph.message import add_messages
from dotenv import load_dotenv

import sqlite3


load_dotenv()

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",  
)

class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def chat_node(state:ChatState):
    #user query
    messages = state['messages']

    #send to LLM
    response = llm.invoke(messages)

    #store response to messages
    return {'messages' : [response]}


conn = sqlite3.connect(database="chatbot.db", check_same_thread=False)


checkpoint = SqliteSaver(conn)


graph = StateGraph(ChatState)

#add Nodes
graph.add_node('chat_node', chat_node)

#add Edges
graph.add_edge(START, 'chat_node')
graph.add_edge('chat_node', END)

chatbot = graph.compile(checkpointer=checkpoint)

def get_all_threads():

    all_threads = []
    seen_threads = set()

    for ckpt in checkpoint.list(None):

        thread_id = ckpt.config['configurable']['thread_id']

        if thread_id not in seen_threads:

            seen_threads.add(thread_id)
            all_threads.append(thread_id)

    return all_threads


# thread_id = "1"

# config = {
#     'configurable' : {
#         'thread_id' : thread_id
#     }
# }

# initial_state = {
#     'messages' : [HumanMessage(content="What is DBMS")]
# }

# response = chatbot.invoke(initial_state, config=config)

# content = response['messages'][-1].content

# if isinstance(content, list):
#     text = "".join(
#         block["text"] for block in content
#         if isinstance(block, dict) and block.get("type") == "text"
#     )
# else:
#     text = content

# print("AI: ", text)