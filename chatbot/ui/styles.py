import streamlit as st


def inject_custom_css():
    """Apply a minimalist dark-frost glassmorphism theme."""

    css = """<style>
:root {
    --bg-canvas: #0B1020;
    --bg-elevated: #11182C;

    --glass-bg: rgba(19, 27, 49, 0.56);
    --glass-bg-strong: rgba(23, 32, 58, 0.72);
    --glass-bg-hover: rgba(34, 46, 80, 0.68);
    --glass-sidebar: rgba(12, 18, 36, 0.68);

    --glass-border: rgba(255, 255, 255, 0.10);
    --glass-border-strong: rgba(255, 255, 255, 0.16);
    --glass-highlight: inset 0 1px 0 rgba(255, 255, 255, 0.10);

    --text-primary: #F1F5F9;
    --text-secondary: #A8B3CF;
    --text-muted: #7482A1;

    --accent: #818CF8;
    --accent-strong: #6366F1;
    --accent-cyan: #38BDF8;
    --accent-soft: rgba(129, 140, 248, 0.14);
    --accent-border: rgba(129, 140, 248, 0.34);

    --danger: #F87171;
    --danger-soft: rgba(248, 113, 113, 0.14);

    --shadow-sm: 0 6px 20px rgba(0, 0, 0, 0.24);
    --shadow-md: 0 14px 38px rgba(0, 0, 0, 0.34);
    --shadow-lg: 0 22px 60px rgba(0, 0, 0, 0.44);

    --radius-sm: 10px;
    --radius-md: 14px;
    --radius-lg: 20px;
    --radius-xl: 26px;
}

/* Application canvas with soft ambient light behind frosted glass */
html,
body,
[data-testid="stAppViewContainer"] {
    background:
        radial-gradient(circle at 12% 10%, rgba(99, 102, 241, 0.22), transparent 34%),
        radial-gradient(circle at 86% 14%, rgba(56, 189, 248, 0.16), transparent 30%),
        radial-gradient(circle at 75% 86%, rgba(124, 58, 237, 0.15), transparent 38%),
        linear-gradient(155deg, #090D1A 0%, #0D1426 48%, #090F1E 100%) !important;
    background-attachment: fixed !important;
    color: var(--text-primary);
}

[data-testid="stHeader"] {
    background: transparent !important;
}

[data-testid="stMain"] {
    background: transparent !important;
}

[data-testid="stMainBlockContainer"] {
    max-width: 980px;
    padding-top: 2.2rem;
    padding-bottom: 7rem;
}

/* Sidebar frosted glass panel */
[data-testid="stSidebar"] {
    background: var(--glass-sidebar) !important;
    backdrop-filter: blur(28px) saturate(140%);
    -webkit-backdrop-filter: blur(28px) saturate(140%);
    border-right: 1px solid var(--glass-border);
    box-shadow: 10px 0 40px rgba(0, 0, 0, 0.28);
}

[data-testid="stSidebar"] > div:first-child {
    background: transparent !important;
}

[data-testid="stSidebarContent"] {
    padding: 1.25rem 0.9rem 1rem;
}

[data-testid="stSidebar"] hr {
    border-color: var(--glass-border);
    margin: 1rem 0;
}

/* Sidebar branding */
.sidebar-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 6px 8px 22px;
}

.sidebar-brand-mark {
    width: 38px;
    height: 38px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 12px;
    background: linear-gradient(135deg, rgba(129, 140, 248, 0.28), rgba(56, 189, 248, 0.22));
    border: 1px solid rgba(165, 180, 252, 0.35);
    box-shadow: var(--glass-highlight), 0 8px 22px rgba(99, 102, 241, 0.22);
    color: #FFFFFF;
}

.sidebar-brand-text {
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.sidebar-brand-name {
    color: var(--text-primary);
    font-size: 15px;
    font-weight: 650;
    letter-spacing: -0.02em;
    line-height: 1.2;
}

.sidebar-brand-caption {
    color: var(--text-muted);
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
}

.sidebar-section-label {
    padding: 6px 8px 10px;
    color: var(--text-muted);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
}

.sidebar-footer {
    padding: 4px 8px 8px;
    color: var(--text-muted);
    font-size: 11px;
    line-height: 1.6;
}

/* Global buttons */
.stButton > button {
    min-height: 40px;
    border-radius: 12px;
    border: 1px solid var(--glass-border);
    background: var(--glass-bg);
    color: var(--text-primary);
    font-size: 13px;
    font-weight: 500;
    box-shadow: var(--glass-highlight), var(--shadow-sm);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    transition: background 180ms ease, border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
}

.stButton > button:hover {
    border-color: var(--accent-border);
    background: var(--glass-bg-hover);
    color: #FFFFFF;
    box-shadow: var(--glass-highlight), var(--shadow-md);
    transform: translateY(-1px);
}

.stButton > button:focus:not(:active) {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(129, 140, 248, 0.20);
}

/* Primary action buttons */
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, rgba(129, 140, 248, 0.88), rgba(99, 102, 241, 0.88));
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 0.22);
    box-shadow: var(--glass-highlight), 0 8px 24px rgba(99, 102, 241, 0.30);
}

.stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, rgba(129, 140, 248, 0.98), rgba(79, 70, 229, 0.98));
    color: #FFFFFF;
    box-shadow: var(--glass-highlight), 0 12px 28px rgba(99, 102, 241, 0.40);
}

/* Sidebar conversation list buttons */
[data-testid="stSidebar"] .stButton > button {
    width: 100%;
    min-height: 39px;
    justify-content: flex-start;
    text-align: left;
    border-radius: 11px;
    border: 1px solid transparent;
    background: transparent;
    box-shadow: none;
    backdrop-filter: none;
    -webkit-backdrop-filter: none;
    color: var(--text-secondary);
    font-size: 12.5px;
    font-weight: 450;
    padding: 0 10px;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(255, 255, 255, 0.06);
    border-color: var(--glass-border);
    color: var(--text-primary);
    box-shadow: none;
    transform: none;
}

[data-testid="stSidebar"] .stButton > button[kind="primary"] {
    background: linear-gradient(135deg, rgba(129, 140, 248, 0.82), rgba(99, 102, 241, 0.78));
    border: 1px solid rgba(255, 255, 255, 0.18);
    color: #FFFFFF;
    font-weight: 550;
    justify-content: center;
    box-shadow: var(--glass-highlight), 0 8px 20px rgba(99, 102, 241, 0.25);
}

[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, rgba(129, 140, 248, 0.96), rgba(79, 70, 229, 0.94));
    border-color: rgba(255, 255, 255, 0.26);
    color: #FFFFFF;
}

/* Compact popover icon buttons */
[data-testid="stSidebar"] [data-testid="stPopover"] > button {
    min-height: 36px;
    min-width: 32px;
    padding: 0 6px;
    border-radius: 10px;
    border: 1px solid transparent;
    background: transparent;
    color: var(--text-muted);
    justify-content: center;
    box-shadow: none;
}

[data-testid="stSidebar"] [data-testid="stPopover"] > button:hover {
    background: rgba(255, 255, 255, 0.07);
    border-color: var(--glass-border);
    color: var(--text-primary);
}

/* Popover glass surface */
[data-testid="stPopoverBody"] {
    background: rgba(16, 23, 43, 0.88) !important;
    backdrop-filter: blur(24px) saturate(150%);
    -webkit-backdrop-filter: blur(24px) saturate(150%);
    border: 1px solid var(--glass-border-strong);
    border-radius: 16px;
    box-shadow: var(--glass-highlight), var(--shadow-lg);
    color: var(--text-primary);
}

[data-testid="stPopoverBody"] p {
    font-size: 13px;
    color: var(--text-secondary);
}

/* Main workspace header card */
.workspace-header {
    position: relative;
    padding: 26px 30px;
    margin-bottom: 22px;
    overflow: hidden;
    border: 1px solid var(--glass-border-strong);
    border-radius: var(--radius-xl);
    background: linear-gradient(135deg, rgba(24, 34, 62, 0.62), rgba(16, 23, 44, 0.44));
    backdrop-filter: blur(26px) saturate(145%);
    -webkit-backdrop-filter: blur(26px) saturate(145%);
    box-shadow: var(--glass-highlight), var(--shadow-md);
}

.workspace-header::after {
    content: "";
    position: absolute;
    width: 280px;
    height: 280px;
    top: -155px;
    right: -65px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(56, 189, 248, 0.16), transparent 68%);
    pointer-events: none;
}

.workspace-kicker {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 12px;
    color: var(--accent-cyan);
    font-size: 10px;
    font-weight: 650;
    letter-spacing: 0.16em;
    text-transform: uppercase;
}

.workspace-kicker-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--accent-cyan);
    box-shadow: 0 0 0 4px rgba(56, 189, 248, 0.16);
}

.workspace-header h1 {
    margin: 0;
    color: var(--text-primary);
    font-size: clamp(24px, 3vw, 32px);
    font-weight: 680;
    letter-spacing: -0.03em;
    line-height: 1.2;
}

.workspace-header p {
    margin: 10px 0 0;
    max-width: 600px;
    color: var(--text-secondary);
    font-size: 13.5px;
    line-height: 1.7;
}

.workspace-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 18px;
}

.workspace-tag {
    display: inline-flex;
    align-items: center;
    padding: 5px 11px;
    border: 1px solid rgba(129, 140, 248, 0.24);
    border-radius: 999px;
    background: rgba(129, 140, 248, 0.10);
    color: #CBD5F5;
    font-size: 9.5px;
    font-weight: 600;
    letter-spacing: 0.08em;
}

/* Welcome empty state */
.welcome-panel {
    padding: 36px 28px;
    margin: 22px 0;
    text-align: center;
    border: 1px solid var(--glass-border);
    border-radius: var(--radius-xl);
    background: rgba(19, 27, 49, 0.42);
    backdrop-filter: blur(22px) saturate(135%);
    -webkit-backdrop-filter: blur(22px) saturate(135%);
    box-shadow: var(--glass-highlight), var(--shadow-sm);
}

.welcome-icon {
    width: 50px;
    height: 50px;
    display: flex;
    align-items: center;
    justify-content: center;
    margin: 0 auto 16px;
    border-radius: 15px;
    background: linear-gradient(135deg, rgba(129, 140, 248, 0.20), rgba(56, 189, 248, 0.14));
    border: 1px solid rgba(165, 180, 252, 0.24);
    box-shadow: var(--glass-highlight);
    color: #C7D2FE;
}

.welcome-panel h2 {
    margin: 0;
    color: var(--text-primary);
    font-size: 19px;
    font-weight: 620;
    letter-spacing: -0.02em;
}

.welcome-panel p {
    max-width: 500px;
    margin: 10px auto 0;
    color: var(--text-secondary);
    font-size: 13.5px;
    line-height: 1.75;
}

/* Chat message cards */
[data-testid="stChatMessage"] {
    padding: 16px 20px;
    margin: 12px 0;
    border: 1px solid var(--glass-border);
    border-radius: 18px;
    background: var(--glass-bg);
    backdrop-filter: blur(22px) saturate(140%);
    -webkit-backdrop-filter: blur(22px) saturate(140%);
    box-shadow: var(--glass-highlight), var(--shadow-sm);
}

[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] {
    color: var(--text-primary);
    font-size: 14px;
    line-height: 1.75;
}

[data-testid="stChatMessage"] pre {
    background: rgba(9, 13, 26, 0.72) !important;
    border: 1px solid var(--glass-border);
    border-radius: 12px;
}

[data-testid="stChatMessage"] code {
    border-radius: 5px;
}

/* Bottom chat input dock */
[data-testid="stBottom"] {
    background: transparent !important;
}

[data-testid="stBottom"] > div {
    background: linear-gradient(to top, rgba(9, 13, 26, 0.90) 45%, transparent) !important;
}

[data-testid="stChatInput"] {
    border: 1px solid var(--glass-border-strong);
    border-radius: 20px;
    background: rgba(18, 25, 46, 0.80);
    backdrop-filter: blur(26px) saturate(150%);
    -webkit-backdrop-filter: blur(26px) saturate(150%);
    box-shadow: var(--glass-highlight), var(--shadow-lg);
    padding: 4px;
    transition: border-color 180ms ease, box-shadow 180ms ease;
}

[data-testid="stChatInput"]:focus-within {
    border-color: var(--accent-border);
    box-shadow: var(--glass-highlight), 0 0 0 3px rgba(129, 140, 248, 0.16), var(--shadow-lg);
}

[data-testid="stChatInput"] textarea {
    background: transparent !important;
    color: var(--text-primary) !important;
    font-size: 13.5px !important;
    border: none !important;
    box-shadow: none !important;
}

[data-testid="stChatInput"] textarea::placeholder {
    color: var(--text-muted) !important;
}

/* Form inputs */
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea {
    border-radius: 11px;
    border: 1px solid var(--glass-border);
    background: rgba(11, 16, 32, 0.62);
    color: var(--text-primary);
    font-size: 13px;
}

[data-testid="stTextInput"] input:focus,
[data-testid="stTextArea"] textarea:focus {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(129, 140, 248, 0.16);
}

/* File upload zone */
[data-testid="stFileUploaderDropzone"] {
    border: 1px dashed rgba(129, 140, 248, 0.36);
    border-radius: 14px;
    background: rgba(19, 27, 49, 0.48);
}

[data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--accent);
    background: rgba(34, 46, 80, 0.56);
}

/* Tool execution status widget */
[data-testid="stStatusWidget"] {
    border: 1px solid var(--glass-border);
    border-radius: 15px;
    background: var(--glass-bg-strong);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    box-shadow: var(--glass-highlight), var(--shadow-sm);
    overflow: hidden;
}

/* Dividers and base typography */
hr {
    border-color: var(--glass-border);
}

h1, h2, h3 {
    color: var(--text-primary);
    letter-spacing: -0.025em;
}

label {
    color: var(--text-secondary) !important;
    font-size: 12px !important;
}

a {
    color: var(--accent-cyan);
    text-decoration: none;
}

a:hover {
    text-decoration: underline;
}

/* Responsive layout */
@media (max-width: 768px) {
    [data-testid="stMainBlockContainer"] {
        padding: 1rem 0.85rem 6rem;
    }

    .workspace-header {
        padding: 21px 18px;
        border-radius: 20px;
    }

    .workspace-header h1 {
        font-size: 24px;
    }

    .welcome-panel {
        padding: 26px 18px;
    }

    [data-testid="stChatMessage"] {
        padding: 14px;
        border-radius: 16px;
    }
}
</style>"""

    st.markdown(css, unsafe_allow_html=True)