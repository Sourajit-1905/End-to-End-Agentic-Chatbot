from chatBot_backend import chatbot
from langchain_core.messages import BaseMessage, HumanMessage

import streamlit as st


def stream_response(user_input):
    for message_chunk, metadata in chatbot.stream(
        {"messages": [HumanMessage(content=user_input)]},
        config=CONFIG,
        stream_mode="messages",
    ):
        content = message_chunk.content
        if isinstance(content, list):
            text = "".join(
                block["text"] for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
        else:
            text = content

        if text:
            yield text
    

CONFIG = {
    'configurable':{
        'thread_id' : 'thread-1'
    }
}

st.title("End-to-End Agentic Chatbot with LangGraph")

if 'message_history' not in st.session_state:
    st.session_state['message_history'] = []


for message in st.session_state['message_history']:
    with st.chat_message(message['role']):
        st.text(message['content'])


user_input = st.chat_input("Type Here")

if user_input:
    st.session_state["message_history"].append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        ai_message = st.write_stream(stream_response(user_input))

    st.session_state["message_history"].append({"role": "assistant", "content": ai_message})