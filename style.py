"""Visual style for the Streamlit page: soft pastel glass look. CSS only, no logic."""

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600&family=Inter:wght@400;500;600&display=swap');

:root {
  --ink: #2A2930;
  --muted: #8A8794;
  --coral: #F2795B;
  --glass: rgba(255, 255, 255, 0.55);
  --glass-strong: rgba(255, 255, 255, 0.78);
  --glass-edge: rgba(255, 255, 255, 0.9);
  --shadow: 0 10px 40px -12px rgba(120, 90, 140, 0.22), 0 2px 6px rgba(120, 90, 140, 0.06);
}

/* ---------- Page ---------- */
html, body, .stApp, [class*="st-"], button, input, textarea, select {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}
.stApp {
  background:
    radial-gradient(60% 45% at 0% 100%, rgba(244, 170, 170, 0.55) 0%, rgba(244, 170, 170, 0) 70%),
    radial-gradient(55% 50% at 100% 100%, rgba(196, 168, 238, 0.65) 0%, rgba(196, 168, 238, 0) 70%),
    radial-gradient(40% 30% at 55% 100%, rgba(240, 190, 220, 0.45) 0%, rgba(240, 190, 220, 0) 70%),
    linear-gradient(180deg, #F3F2F5 0%, #EFEDF2 55%, #EADDEB 100%);
  background-attachment: fixed;
}
header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer { visibility: hidden; }
.block-container { max-width: 1180px; padding-top: 2.5rem; padding-bottom: 3rem; }
.stHtml { display: none; }  /* the element that carries this stylesheet */

h1, h2, h3, h4, .hero-title, .card-title, .swatch-name {
  font-family: 'Poppins', 'Inter', sans-serif !important;
  color: var(--ink);
  letter-spacing: -0.01em;
}

/* ---------- Hero ---------- */
.hero { display: flex; align-items: center; gap: 20px; margin: 0 0 10px; }
.orb {
  width: 64px; height: 64px; border-radius: 50%; flex: none;
  background: radial-gradient(circle at 34% 28%, #FFFFFF 0%, #FFE1D6 10%, #F7A08A 34%, #EE6F63 62%, #C95A8E 100%);
  box-shadow: 0 14px 30px -6px rgba(238, 111, 99, 0.55), inset -6px -8px 16px rgba(160, 60, 120, 0.25);
}
.orb.small { width: 18px; height: 18px; box-shadow: 0 4px 10px -2px rgba(238, 111, 99, 0.5); }
.hero-title { font-size: 2.6rem !important; font-weight: 300 !important; line-height: 1.05; margin: 0; padding: 0 !important; }
.hero-title b { font-weight: 600; }
.hero-sub { color: var(--muted); font-size: 0.98rem; margin-top: 6px; max-width: 620px; }

/* ---------- Glass cards ---------- */
.st-key-card_src, .st-key-card_tgt, .st-key-card_result {
  background: var(--glass);
  backdrop-filter: blur(22px) saturate(140%);
  -webkit-backdrop-filter: blur(22px) saturate(140%);
  border: 1px solid var(--glass-edge);
  border-radius: 30px;
  box-sizing: border-box;
  padding: 26px 26px 22px;
  box-shadow: var(--shadow);
}
.st-key-card_result { margin-top: 18px; padding: 30px; }
.st-key-card_src [data-testid="stElementContainer"],
.st-key-card_tgt [data-testid="stElementContainer"],
.st-key-card_result [data-testid="stElementContainer"],
.st-key-card_result [data-testid="stHorizontalBlock"],
[class*="st-key-card_"] [data-testid="stElementContainer"] > div { width: 100% !important; max-width: 100%; }
.eyebrow {
  font-size: 0.68rem; font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase;
  color: var(--muted); margin-bottom: 2px;
}
.card-title { font-size: 1.45rem; font-weight: 500; margin: 0 0 4px; }

/* ---------- Inputs ---------- */
[data-testid="stWidgetLabel"] p { font-size: 0.8rem; font-weight: 500; color: #6E6B78; }
div[data-baseweb="select"] > div {
  background: var(--glass-strong) !important;
  border: 1px solid rgba(255, 255, 255, 0.95) !important;
  border-radius: 16px !important;
  min-height: 46px;
  box-shadow: 0 2px 10px -4px rgba(120, 90, 140, 0.15);
  transition: box-shadow .2s ease;
}
div[data-baseweb="select"] > div:hover { box-shadow: 0 6px 18px -6px rgba(120, 90, 140, 0.28); }
div[data-baseweb="popover"] ul { border-radius: 16px; }

/* Segmented "Start from" control */
.stRadio div[role="radiogroup"] {
  background: rgba(255, 255, 255, 0.4); border: 1px solid rgba(255, 255, 255, 0.9);
  padding: 4px; border-radius: 999px; gap: 2px; display: inline-flex; flex-wrap: nowrap;
}
.stRadio div[role="radiogroup"] > label {
  padding: 7px 16px; border-radius: 999px; margin: 0 !important; cursor: pointer;
  transition: background .2s ease, box-shadow .2s ease;
}
.stRadio div[role="radiogroup"] > label > div:first-child { display: none; }  /* hide the dot */
.stRadio div[role="radiogroup"] > label p { font-size: 0.82rem; font-weight: 500; color: #6E6B78; }
.stRadio div[role="radiogroup"] > label:has(input:checked) { background: #fff; box-shadow: var(--shadow); }
.stRadio div[role="radiogroup"] > label:has(input:checked) p { color: var(--ink); }

/* Buttons: white pills */
.stButton > button {
  border-radius: 999px; border: 1px solid rgba(255, 255, 255, 0.95);
  background: rgba(255, 255, 255, 0.8); color: var(--ink); font-weight: 500;
  padding: 8px 20px; box-shadow: 0 4px 14px -6px rgba(120, 90, 140, 0.3);
  transition: transform .15s ease, box-shadow .2s ease;
}
.stButton > button:hover {
  border-color: #fff; color: var(--coral); transform: translateY(-1px);
  box-shadow: 0 10px 22px -8px rgba(238, 111, 99, 0.45);
}

/* Upload / camera */
[data-testid="stFileUploaderDropzone"], [data-testid="stCameraInput"] > div {
  background: rgba(255, 255, 255, 0.5); border: 1.5px dashed rgba(180, 160, 200, 0.6); border-radius: 20px;
}
[data-testid="stFileUploaderDropzone"] button {
  white-space: nowrap; border-radius: 999px; background: #fff; border: 1px solid rgba(255, 255, 255, 0.95);
  box-shadow: 0 4px 14px -6px rgba(120, 90, 140, 0.3); padding: 6px 18px;
}
[class*="st-key-card_"] [data-testid="stImage"],
[class*="st-key-card_"] [data-testid="stImageContainer"],
[class*="st-key-card_"] [data-testid="stImage"] img { width: 100% !important; max-width: 100% !important; height: auto; box-sizing: border-box; }
[data-testid="stImage"] img { border-radius: 20px; border: 4px solid #fff; box-shadow: var(--shadow); }

/* Alerts as soft tinted glass */
[data-testid="stAlert"] > div { border-radius: 18px; border: 1px solid rgba(255, 255, 255, 0.8); }
[data-testid="stCaptionContainer"] { color: var(--muted); }
hr { border-color: rgba(140, 120, 160, 0.15) !important; margin: 1.2rem 0 !important; }

/* ---------- Swatches ---------- */
.swatch { margin-bottom: 14px; }
.votes { display: inline-block; font-size: 0.85rem; color: #4A4752; padding: 6px 14px; border-radius: 999px;
  background: rgba(255, 255, 255, 0.75); border: 1px solid #fff; box-shadow: 0 4px 14px -8px rgba(120, 90, 140, 0.35); }
.st-key-card_src, .st-key-card_tgt { margin-top: 14px; }
.swatch-title { font-size: 0.68rem; font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase;
  color: var(--muted); margin-bottom: 10px; display: flex; align-items: center; gap: 8px; }
.swatch-chip {
  position: relative; border-radius: 26px; border: 5px solid #fff; overflow: hidden;
  box-shadow: 0 16px 36px -14px rgba(90, 60, 100, 0.4);
}
.swatch-chip::after {  /* soft gloss so flat color reads like the reference imagery */
  content: ""; position: absolute; inset: 0;
  background:
    radial-gradient(70% 60% at 22% 18%, rgba(255, 255, 255, 0.38) 0%, rgba(255, 255, 255, 0) 60%),
    linear-gradient(180deg, rgba(255, 255, 255, 0) 60%, rgba(0, 0, 0, 0.06) 100%);
}
.swatch-name { font-weight: 500; font-size: 1.05rem; margin-top: 12px; }
.swatch-sub { color: var(--muted); font-size: 0.82rem; }
.swatch-note { font-size: 0.8rem; margin-top: 6px; display: inline-block; padding: 3px 10px;
  border-radius: 12px; background: rgba(255, 255, 255, 0.7); color: #5E5B67; line-height: 1.35; }
.swatch-ideal { display: flex; align-items: center; gap: 8px; font-size: 0.78rem; color: var(--muted);
  margin-bottom: 10px; }
.swatch-ideal-dot { width: 22px; height: 22px; border-radius: 50%; border: 3px solid #fff; flex: none;
  box-shadow: 0 4px 10px -4px rgba(90, 60, 100, 0.45); }


</style>
"""

HERO = """
<div class="hero">
  <div class="orb"></div>
  <div>
    <h1 class="hero-title">Shade<b>AI</b></h1>
  </div>
</div>
"""


def card_header(number, eyebrow, title):
    """Small numbered eyebrow above a card title, like '01 · Source'."""
    return (
        f'<div class="eyebrow">{number} · {eyebrow}</div>'
        f'<div class="card-title">{title}</div>'
    )
