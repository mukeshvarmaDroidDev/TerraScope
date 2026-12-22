"""The design system: colours, page styles, and the parts shared by every page."""
from datetime import date

import streamlit as st

from config.settings import APP_TITLE, CLASS_COLORS, CLASSES, NODATA_CLASS, PROJECT_ROOT

FOREST = "#12382b"  # hero, call to action and footer
NEUTRAL = "#c3ccc6"  # "No change", which has no colour in settings.py
NODATA_COLOR = "#969696"
STATIC_DIR = PROJECT_ROOT / "static"

TAGLINE = "Understand how our planet is changing through satellite intelligence."
DEMO_LABEL = "DEMO DATA – NOT REAL-WORLD RESULTS"

# Page files, relative to app.py. Every link in the app uses these names.
FOLDER = "modules/visualization/pages/"
WORKSPACE, HOME, EXPLORE, METHODOLOGY, ABOUT = [
    FOLDER + name for name in ("workspace.py", "home.py", "explore.py", "methodology.py", "about.py")]
# The first page opens when TerraScope starts.
PAGE_TITLES = {WORKSPACE: "Workspace", EXPLORE: "Explore", METHODOLOGY: "Methodology",
               ABOUT: "About", HOME: "Home"}

# "st-key-name" is the class Streamlit gives to st.container(key="name").
CSS = """
<style>
.st-key-scripts { display: none; }
.stMainBlockContainer { max-width: 1200px; padding-top: 5.5rem; padding-bottom: 0; }
h1, h2, h3, h4 { font-family: "Schibsted Grotesk", sans-serif; letter-spacing: -0.02em; text-wrap: balance; }

/* Open workspace button, fixed inside the top bar */
.st-key-nav_start { position: fixed; top: 0.7rem; right: 3.6rem; z-index: 999991; width: auto; }
.st-key-nav_start a, .st-key-hero_start a, .st-key-cta_start a {
  background: #1f6f54; border-radius: 8px; padding: 0.45rem 1rem; }
.st-key-nav_start a *, .st-key-hero_start a *, .st-key-cta_start a * { color: #fff; font-weight: 600; }
.st-key-nav_start a:hover { background: #185a44; }

/* Dark green areas: hero and call to action */
.st-key-hero, .st-key-cta { background: #12382b; border-radius: 20px; overflow: hidden; }
.st-key-hero { padding: 0 0 0 clamp(1.5rem, 5vw, 4rem); }
.st-key-cta { padding: clamp(2rem, 5vw, 3.5rem); margin-top: 4rem; }
.st-key-hero h1, .st-key-cta h2 { color: #fff; padding: 0 0 0.8rem; }
.st-key-hero h1 { font-size: clamp(2.4rem, 5.2vw, 4rem); line-height: 1.05; font-weight: 700; }
.st-key-hero p, .st-key-cta p { color: #cfe0d6; font-size: 1.125rem; line-height: 1.6; max-width: 34rem; }
.st-key-hero_text { padding: 2.5rem 0; gap: 1.6rem; }
.st-key-cta { gap: 1.2rem; }
.st-key-hero_start a, .st-key-cta_start a { background: #fff; padding: 0.7rem 1.3rem; }
.st-key-hero_start a *, .st-key-cta_start a * { color: #12382b; }
.st-key-hero_start a:hover, .st-key-cta_start a:hover { background: #dcebe2; }
.st-key-hero_how a { border: 1px solid #6f9583; border-radius: 8px; padding: 0.7rem 1.3rem; }
.st-key-hero_how a * { color: #fff; font-weight: 600; }
.st-key-hero_how a:hover { background: #1d4c3b; }
.st-key-hero a p, .st-key-cta a p { font-size: 1rem; }
.st-key-hero a:focus-visible, .st-key-cta a:focus-visible { outline: 3px solid #a9c9b8; outline-offset: 2px; }

/* A familiar menu icon for the button that opens the page menu on small screens */
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] { font-size: 0; }
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"]::before { content: "menu"; font-size: 26px; }

/* Page sections */
.ts-head { margin: 4.5rem 0 1.75rem; max-width: 44rem; }
.ts-head h2 { font-size: clamp(1.6rem, 3vw, 2.2rem); line-height: 1.15; margin: 0; padding: 0; font-weight: 700; }
.ts-head p { margin: 0.7rem 0 0; font-size: 1.08rem; line-height: 1.6; color: #55635c; }
.ts-icon { font-family: "Material Symbols Rounded"; font-size: 28px; line-height: 1; color: #1f6f54;
  font-weight: 400; font-feature-settings: "liga"; -webkit-font-feature-settings: "liga"; }
.ts-grid { display: grid; gap: 0 2.5rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 270px), 1fr)); }
.ts-item { border-top: 1px solid #dbe2dc; padding: 1.4rem 0 1.8rem; }
.ts-item h3 { font-size: 1.15rem; margin: 0.7rem 0 0.3rem; padding: 0; font-weight: 650; }
.ts-item p, .ts-class p, .ts-step p { margin: 0; line-height: 1.55; color: #55635c; }

/* Categories */
.ts-classes { display: grid; gap: 1.5rem 1rem; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
.ts-class i { display: block; height: 10px; border-radius: 3px; margin-bottom: 0.8rem; }
.ts-class b { display: block; margin-bottom: 0.2rem; }
.ts-class p { font-size: 0.93rem; }
.ts-note { margin-top: 1.5rem; color: #55635c; }

/* Four steps joined by a line */
ol.ts-steps.ts-steps { display: grid; grid-template-columns: repeat(4, 1fr); list-style: none; margin: 0; padding: 0; }
li.ts-step.ts-step { position: relative; padding: 0 1.5rem 0 0; margin: 0; }
.ts-step::before { content: ""; position: absolute; top: 17px; left: 0; right: 0; height: 2px; background: #cfdcd4; }
.ts-step:last-child::before { right: auto; width: 36px; }
.ts-step span { position: relative; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 50%;
  background: #1f6f54; color: #fff; font-weight: 700; margin-bottom: 1rem; }
.ts-step h3 { font-size: 1.08rem; margin: 0 0 0.3rem; padding: 0; font-weight: 650; }

/* Demo preview */
.st-key-preview { background: #fff; border: 1px solid #dbe2dc; border-radius: 14px;
  padding: clamp(1rem, 3vw, 2rem); }
.ts-demo { background: #fff4d6; color: #5c4300; border: 1px solid #ecd28a; border-radius: 8px;
  padding: 0.6rem 0.9rem; font-weight: 700; }
.ts-demo small { display: block; font-weight: 400; font-size: 0.92rem; }
.ts-rows { width: 100%; border-collapse: collapse; }
.ts-rows th, .ts-rows td { padding: 0.55rem 0; border: 0; border-bottom: 1px solid #e6ebe7; text-align: left; font-weight: 400; }
.ts-rows td:last-child { text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ts-rows tr:last-child > * { border-bottom: 0; }
.ts-rows small { display: block; margin-left: 1.3rem; color: #55635c; }
.ts-dot { display: inline-block; width: 12px; height: 12px; border-radius: 2px; margin-right: 0.55rem; }

/* Why TerraScope */
.ts-why { display: grid; grid-template-columns: 1fr 1.4fr; gap: 1.5rem 4rem; margin-top: 4.5rem; }
.ts-why h2 { font-size: clamp(1.6rem, 3vw, 2.2rem); line-height: 1.15; margin: 0; padding: 0; font-weight: 700; }
.ts-why ul { list-style: none; margin: 0; padding: 0; }
.ts-why li { margin: 0; padding: 0.95rem 0; border-bottom: 1px solid #dbe2dc; display: flex; gap: 0.8rem; font-size: 1.05rem; }
.ts-why li:first-child { padding-top: 0; }
.ts-why .ts-icon { font-size: 22px; }

/* Footer */
.st-key-footer { margin-top: 5rem; padding: 2.5rem 0 2rem; border-top: 1px solid #dbe2dc; font-size: 0.95rem; }
.st-key-footer h4 { font-size: 0.98rem; margin: 0 0 0.6rem; padding: 0; font-weight: 650; }
.st-key-footer p, .st-key-footer li { color: #55635c; font-size: 0.95rem; line-height: 1.6; }
.st-key-footer ul { list-style: none; margin: 0; padding: 0; }
.st-key-footer li { margin: 0; padding: 0.12rem 0; }
.st-key-footer_links { gap: 0.25rem; margin-top: -0.6rem; }
.st-key-footer_links a { padding: 0.12rem 0; background: none; }
.st-key-footer_links a:hover p { text-decoration: underline; }
.ts-copy { border-top: 1px solid #dbe2dc; padding-top: 1.2rem; }

@media (max-width: 768px) {
  .st-key-nav_start { display: none; }
  .stMainBlockContainer { padding-top: 4.5rem; }
  .st-key-hero { padding: 0 0 0 1.5rem; }
  .st-key-hero_text { padding: 2rem 1.5rem 0 0; }
  .ts-head, .ts-why { margin-top: 3.25rem; }
  .ts-why { grid-template-columns: 1fr; }
  ol.ts-steps.ts-steps { grid-template-columns: 1fr; gap: 1.6rem; }
  li.ts-step.ts-step { padding: 0 0 0 3.4rem; }
  .ts-step span { position: absolute; left: 0; top: 0; }
  .ts-step::before { top: 0; bottom: -1.6rem; left: 17px; right: auto; width: 2px; height: auto; }
  .ts-step:last-child::before { display: none; }
  .ts-classes { grid-template-columns: 1fr 1fr; }
}
</style>
"""


# On small screens the page menu covers the page, so close it after a choice.
CLOSE_MENU = """
<script>
  {  // Page: PAGE_NAME (a new name makes Streamlit run this script again)
    const menu = document.querySelector('[data-testid="stSidebar"][data-collapsed="false"]');
    if (innerWidth <= 768 && menu) menu.querySelector('[data-testid="stSidebarCollapseButton"] button')?.click();
  }
</script>
"""


def show_header(page_name: str) -> None:
    """Page styles, logo and the Open workspace button in the top bar."""
    st.html(CSS)
    with st.container(key="scripts"):
        st.html(CLOSE_MENU.replace("PAGE_NAME", page_name), unsafe_allow_javascript=True)
    # The first logo is for the dark side panel, the second for the light top bar.
    st.logo(str(STATIC_DIR / "logo_light.svg"), size="large", icon_image=str(STATIC_DIR / "logo.svg"))
    if page_name != PAGE_TITLES[WORKSPACE]:
        with st.container(key="nav_start"):
            st.page_link(WORKSPACE, label="Open workspace")


def show_footer() -> None:
    with st.container(key="footer"):
        about, links, abilities, project = st.columns([1.7, 0.8, 1.2, 1.4], gap="large")
        about.html(f"<h4>{APP_TITLE}</h4><p>{TAGLINE}</p>")
        with links:
            st.html("<h4>Pages</h4>")
            with st.container(key="footer_links"):
                for page, title in PAGE_TITLES.items():
                    st.page_link(page, label=title)
        abilities.html("<h4>What it does</h4><ul><li>Image comparison</li><li>Change detection</li>"
                       "<li>Area measurement</li><li>Environmental indicators</li><li>PDF reports</li></ul>")
        project.html("<h4>Project</h4><p>A hackathon project by a team of four, designed for free "
                     "Sentinel-2 satellite images.</p><p>Earth image: NASA Blue Marble. "
                     "Map data: OpenStreetMap contributors.</p>")
        st.html(f'<p class="ts-copy">© {date.today().year} {APP_TITLE}</p>')


def use_full_screen() -> None:
    """Give the workspace map the whole window. Other pages keep their margins."""
    st.html("""<style>
      .stMainBlockContainer { max-width: none; padding: 4rem 0.8rem 0; }
      .st-key-results { height: calc(100dvh - 4.9rem); overflow-y: auto; padding: 0 0.6rem 1rem 0.4rem; }
      .st-key-results h2 { font-size: 1.45rem; padding: 0; }
      .st-key-results h3 { font-size: 1.1rem; padding: 0.6rem 0 0; }
      .st-key-results [data-testid="stMetricValue"] { font-size: 1.6rem; }
      [data-testid="stSidebarUserContent"] { padding-bottom: 1.5rem; }
      [data-testid="stSidebarUserContent"] hr { margin: 0.4rem 0; }
      @media (max-width: 768px) { .st-key-results { height: auto; } }
    </style>""")


def section(title: str, text: str = "") -> None:
    """The heading of one page section."""
    st.html(f'<div class="ts-head"><h2>{title}</h2>{f"<p>{text}</p>" if text else ""}</div>')


def icon(name: str) -> str:
    """An icon from Google's Material Symbols, which are included in Streamlit."""
    return f'<span class="ts-icon" aria-hidden="true">{name}</span>'


def class_color(class_id: int) -> str:
    if class_id == NODATA_CLASS:
        return NODATA_COLOR
    return CLASS_COLORS.get(class_id, NEUTRAL)


def color_dot(class_id: int) -> str:
    """A small coloured square followed by the category name, as HTML."""
    return f'<span class="ts-dot" style="background:{class_color(class_id)}"></span>{CLASSES[class_id]}'
