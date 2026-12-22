from langgraph.graph import StateGraph, START, END

from typing import TypedDict, Annotated
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage, BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph.message import add_messages
from dotenv import load_dotenv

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

checkpoint = MemorySaver()
graph = StateGraph(ChatState)

#add Nodes
graph.add_node('chat_node', chat_node)

#add Edges
graph.add_edge(START, 'chat_node')
graph.add_edge('chat_node', END)

chatbot = graph.compile(checkpointer=checkpoint)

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