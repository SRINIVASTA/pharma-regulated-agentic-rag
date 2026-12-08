import streamlit as st


def inject_app_css() -> None:
    css = """
    <style>
    .stApp {
        background-color: #0b0f19;
        color: #f8fafc;
    }
    header[data-testid="stHeader"] {
        background: transparent !important;
    }
    [data-testid="stToolbar"],
    [data-testid="stActionButton"],
    [data-testid="stDecoration"],
    .stAppDeployButton,
    #MainMenu,
    footer {
        display: none !important;
        visibility: hidden !important;
    }
    .block-container {
        padding-top: clamp(1rem, 2.5vh, 2rem) !important;
        padding-bottom: clamp(4.2rem, 8vh, 5.5rem) !important;
        padding-left: clamp(0.75rem, 2.5vw, 2.5rem) !important;
        padding-right: clamp(0.75rem, 2.5vw, 2.5rem) !important;
        max-width: 1400px !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.35rem !important;
        white-space: normal !important;
        overflow-wrap: break-word !important;
    }
    div.stButton > button, div.stDownloadButton > button {
        border-radius: 10px !important;
        border: 1px solid #334155 !important;
        font-weight: 600 !important;
        transition: transform 0.1s ease, border-color 0.15s ease !important;
    }
    div.stButton > button:hover, div.stDownloadButton > button:hover {
        border-color: #38bdf8 !important;
    }
    div.stButton > button:active, div.stDownloadButton > button:active {
        transform: scale(0.98) !important;
    }
    @media (max-width: 640px) {
        .brand-footer {
            font-size: 0.72rem !important;
            padding: 6px 8px !important;
        }
        .footer-disclaimer {
            font-size: 0.65rem !important;
        }
    }
    @media (min-width: 641px) {
        .brand-footer {
            font-size: 0.85rem !important;
            padding: 7px 16px !important;
        }
        .footer-disclaimer {
            font-size: 0.73rem !important;
        }
    }
    .brand-footer {
        position: fixed;
        left: 0;
        bottom: 0;
        width: 100%;
        background-color: #060911 !important;
        border-top: 1px solid #1e293b !important;
        color: #f8fafc !important;
        text-align: center;
        z-index: 99999;
        box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.75);
        line-height: 1.35;
    }
    .brand-footer strong {
        color: #ffffff !important;
    }
    .brand-footer a {
        color: #38bdf8 !important;
        text-decoration: none;
        font-weight: 600;
    }
    .brand-footer a:hover {
        color: #7dd3fc !important;
        text-decoration: underline;
    }
    .footer-separator {
        margin: 0 8px;
        color: #64748b !important;
    }
    .footer-disclaimer {
        display: block;
        color: #94a3b8 !important;
        margin-top: 2px;
    }
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


def render_brand_footer() -> None:
    footer_html = """
    <div class="brand-footer">
        <span>🧬 <strong>Pharma Regulated Agentic AI &amp; RAG Copilot</strong> • Built by <strong>T A Srinivas (Srinivasta)</strong> • Tanakala AI Solutions</span>
        <span class="footer-separator">|</span>
        <a href="https://www.linkedin.com/in/srinivas-t-a-557637119/" target="_blank" rel="noopener noreferrer">LinkedIn</a>
        <span class="footer-separator">•</span>
        <a href="https://srinivasta.github.io" target="_blank" rel="noopener noreferrer">Website</a>
        <span class="footer-separator">•</span>
        <a href="mailto:tasrinivass@gmail.com">Email</a>
        <span class="footer-disclaimer">⚕️ Regulated Clinical Trials &amp; Pharmacovigilance Intelligence Software — For research &amp; GxP compliance workflows only; not clinical or medical advice.</span>
    </div>
    """
    st.markdown(footer_html, unsafe_allow_html=True)
