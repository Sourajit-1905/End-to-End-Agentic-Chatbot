import streamlit as st

SPARKLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" '
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3z"/>'
    '<path d="M19 3v3M20.5 4.5h-3"/>'
    '</svg>'
)


def render_workspace_header():
    """Render the main application header."""

    html = (
        '<div class="workspace-header">'
        '<div class="workspace-kicker">'
        '<span class="workspace-kicker-dot"></span>'
        'PERSONAL AI WORKSPACE'
        '</div>'
        '<h1>End-to-End Agentic Chatbot</h1>'
        '<p>Your intelligent workspace for reasoning, document retrieval, '
        'web search and tool-assisted problem solving.</p>'
        '<div class="workspace-tags">'
        '<span class="workspace-tag">LANGGRAPH</span>'
        '<span class="workspace-tag">GEMINI</span>'
        '<span class="workspace-tag">TOOL CALLING</span>'
        '<span class="workspace-tag">RAG</span>'
        '</div>'
        '</div>'
    )

    st.markdown(html, unsafe_allow_html=True)


def render_welcome_state():
    """Render the welcome panel when a conversation is empty."""

    html = (
        '<div class="welcome-panel">'
        f'<div class="welcome-icon">{SPARKLE_SVG}</div>'
        '<h2>Start a conversation</h2>'
        '<p>Ask questions, explore ideas, search the web, calculate expressions, '
        'retrieve information from your documents or upload files for analysis.</p>'
        '</div>'
    )

    st.markdown(html, unsafe_allow_html=True)