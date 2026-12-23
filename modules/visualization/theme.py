"""The design system: colours, page styles, and the parts shared by every page."""
from datetime import date

import streamlit as st

from config.settings import APP_TITLE, CHANGE_CLASS_IDS, CLASS_COLORS, CLASSES, NODATA_CLASS, PROJECT_ROOT
from modules.integration import accounts

NEUTRAL = "#c3ccc6"  # "No change", which has no colour in settings.py
NODATA_COLOR = "#969696"
STATIC_DIR = PROJECT_ROOT / "static"

TAGLINE = "Understand how our planet is changing through satellite intelligence."
DEMO_LABEL = "DEMO DATA – NOT REAL-WORLD RESULTS"

# Page files, relative to app.py. Every link in the app uses these names.
FOLDER = "modules/visualization/pages/"
WORKSPACE, HOME, FORECAST, EXPLORE, METHODOLOGY, ABOUT = [
    FOLDER + name for name in ("workspace.py", "home.py", "forecast.py", "explore.py", "methodology.py", "about.py")]
# The first page opens when TerraScope starts.
PAGE_TITLES = {WORKSPACE: "Workspace", FORECAST: "Forecast", EXPLORE: "Explore", METHODOLOGY: "Methodology",
               ABOUT: "About", HOME: "Home"}
ANALYSES, PRIVACY = FOLDER + "analyses.py", FOLDER + "privacy.py"

# "st-key-name" is the class Streamlit gives to st.container(key="name").
CSS = """
<style>
.st-key-scripts { display: none; }
.stApp [data-stale="true"] { opacity: 1 !important; transition: none !important; }  /* no fading while the page is drawn again */
.stApp { --ink: #eef2f4; --muted: #a9b4bd; --line: #2a323b; --mark: #ffd24a; }
.stMainBlockContainer { max-width: 1200px; padding-top: 6rem; padding-bottom: 0; }
h1, h2, h3, h4 { font-family: "Schibsted Grotesk", sans-serif; letter-spacing: -0.025em; text-wrap: balance; }
[data-testid="stHeader"] { background: #05070a; border-bottom: 1px solid #1c232a; }
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primary"] p { color: #04120c !important; font-weight: 650; }
[data-testid="stBaseButton-primary"]:disabled { background: #1b2229; }
[data-testid="stBaseButton-primary"]:disabled p { color: #8b97a1 !important; }

/* The logo in the top bar */
[data-testid="stHeaderLogo"], [data-testid="stSidebarLogo"] { height: 2.4rem !important; max-width: none; }
[data-testid="stHeaderLogoContainer"], [data-testid="stLogoLink"] { max-width: none; flex: none; }  /* room for the whole logo */
@media (min-width: 769px) and (max-width: 960px) { .st-key-nav_start { display: none; } }  /* the page links need this space */

/* Open workspace button, fixed inside the top bar */
.st-key-nav_start { position: fixed; top: 0.65rem; right: 3.6rem; z-index: 999991; width: auto; }
.st-key-nav_start a { background: #fff; border-radius: 6px; padding: 0.45rem 1rem; }
.st-key-nav_start a * { color: #07090c; font-weight: 650; }
.st-key-nav_start a:hover { background: var(--mark); }

/* The account in the top bar. Phones show only its icon. */
[class*="st-key-nav_account"] { position: fixed; top: 0.65rem; right: 13.6rem; z-index: 999991; width: auto; }
.st-key-nav_account_map { right: 3.6rem; }
[class*="st-key-nav_account"] a { background: #10161c; border: 1px solid #ffffff59; border-radius: 6px; padding: 0.4rem 0.8rem; }
[class*="st-key-nav_account"] a * { color: #fff; font-weight: 650; white-space: nowrap; }
[class*="st-key-nav_account"] a:hover { border-color: var(--mark); }
@media (max-width: 1200px) { [class*="st-key-nav_account"] { right: 3.6rem; } }
@media (min-width: 769px) and (max-width: 1200px) { .stApp:has(.st-key-nav_account) .st-key-nav_start { display: none; } }
@media (min-width: 769px) and (max-width: 1000px) { [class*="st-key-nav_account"] { display: none; } }  /* the page is in the menu too */
@media (max-width: 480px) { [class*="st-key-nav_account"] { right: 0.8rem; } [class*="st-key-nav_account"] a p { display: none; } }

/* The sign-in window. It appears five seconds after the page opens. */
.st-key-welcome { position: fixed; z-index: 999992; top: 50%; left: 50%; transform: translate(-50%, -50%); width: min(25rem, calc(100vw - 2rem));
  background: #10161c; border: 1px solid #ffffff40; border-radius: 10px; padding: 1.6rem; gap: 0.8rem; box-shadow: 0 0 0 100vmax #05070a99;
  visibility: hidden; animation: ts-welcome 0s 5s forwards; }
.st-key-welcome h3 { padding: 0; font-size: 1.5rem; }
@keyframes ts-welcome { to { visibility: visible; } }

/* A familiar menu icon for the button that opens the page menu on small screens */
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] { font-size: 0; }
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"]::before { content: "menu"; font-size: 26px; }

/* Bands: sections as wide as the window. "light" bands are white. */
[class*="st-key-band_"] { padding: clamp(3.5rem, 8vw, 6.5rem) var(--side); gap: 2.5rem; }
[class*="st-key-band_light"] { background: #fff; --ink: #0b0e12; --muted: #4b5661; --line: #d3d9de; }
[class*="st-key-band_light"] :is(h1, h2, h3, p, li, b, dd, dt) { color: var(--ink); }

/* Section headings. Outside the bands they are smaller, below the page title. */
.ts-head { max-width: 46rem; margin-top: 2.5rem; }
[class*="st-key-band_"] .ts-head { margin-top: 0; }
.stMainBlockContainer h1 { font-size: clamp(2.6rem, 6vw, 4.6rem); font-weight: 800; line-height: 1; letter-spacing: -0.04em; }
.ts-head h2 { font-size: 1.7rem; }
[class*="st-key-band_"] :is(.ts-head, .ts-lead) h2 { font-size: clamp(2rem, 4.4vw, 3.4rem); }
.ts-head h2, .ts-lead h2 { line-height: 1.04; margin: 0; padding: 0; font-weight: 750; color: var(--ink); }
.ts-head p { margin: 1rem 0 0; font-size: 1.15rem; line-height: 1.6; color: var(--muted) !important; }
.ts-icon { font-family: "Material Symbols Rounded"; font-size: 28px; line-height: 1; font-weight: 400;
  font-feature-settings: "liga"; -webkit-font-feature-settings: "liga"; }

/* First white band: one statement beside the facts */
.ts-lead { display: grid; grid-template-columns: 1.25fr 1fr; gap: 2.5rem 5rem; }
.ts-lead p { font-size: 1.15rem; line-height: 1.65; color: var(--muted) !important; margin: 1.4rem 0 0; max-width: 36rem; }
.ts-facts { display: grid; grid-template-columns: 1fr 1fr; gap: 1.6rem 2rem; margin: 0; align-content: start; }
.ts-facts div { border-top: 1px solid var(--ink); padding-top: 0.8rem; }
.ts-facts dt { font-size: 0.92rem; color: var(--muted) !important; font-weight: 400; }
.ts-facts dd { margin: 0.2rem 0 0; font-size: 1.15rem; font-weight: 700; line-height: 1.3; }
.ts-grid { display: grid; gap: 0 2.5rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr)); }
.ts-item { border-top: 1px solid var(--line); padding: 1.3rem 0 1.8rem; }
.ts-item h3 { font-size: 1.2rem; margin: 0 0 0.35rem; padding: 0; font-weight: 700; }
.ts-item p, .ts-class p, .ts-step p { margin: 0; line-height: 1.55; color: var(--muted) !important; }

/* Categories: small pixel pictures that change while you scroll */
.ts-classes { display: grid; gap: 2.2rem 1.5rem; grid-template-columns: repeat(3, 1fr); }
.ts-class div { position: relative; aspect-ratio: 16 / 9; border-radius: 4px; overflow: hidden; margin-bottom: 1rem; }
.ts-class img { position: absolute; inset: 0; width: 100%; height: 100%; }
.ts-class b { display: block; margin-bottom: 0.25rem; font-size: 1.2rem; color: var(--ink); font-family: "Schibsted Grotesk", sans-serif; }
.ts-note { color: var(--muted); margin: 0; }
@keyframes ts-change { from { opacity: 0; } to { opacity: 1; } }
@media (prefers-reduced-motion: no-preference) {
  @supports (animation-timeline: view()) {
    .ts-class .after { animation: ts-change linear both; animation-timeline: view(); animation-range: entry 90% cover 42%; }
  }
}

/* Four steps joined by a line */
ol.ts-steps.ts-steps { display: grid; grid-template-columns: repeat(4, 1fr); list-style: none; margin: 0; padding: 0; }
li.ts-step.ts-step { position: relative; padding: 0 1.8rem 0 0; margin: 0; }
.ts-step::before { content: ""; position: absolute; top: 19px; left: 0; right: 0; height: 2px; background: var(--line); }
.ts-step:last-child::before { right: auto; width: 40px; }
.ts-step span { position: relative; display: grid; place-items: center; width: 40px; height: 40px; border-radius: 50%;
  background: #0b0e12; color: #fff; font-weight: 700; margin-bottom: 1.1rem; }
.ts-step h3 { font-size: 1.3rem; margin: 0 0 0.35rem; padding: 0; font-weight: 700; }

/* Demo preview and result tables */
.ts-demo { background: #ffd24a; color: #2b2000; border-radius: 4px; padding: 0.6rem 0.9rem; font-weight: 700; }
.ts-demo small { display: block; font-weight: 400; font-size: 0.92rem; }
.ts-rows { width: 100%; border-collapse: collapse; }
.ts-rows th, .ts-rows td { padding: 0.55rem 0; border: 0; border-bottom: 1px solid var(--line); text-align: left; font-weight: 400; }
.ts-rows td:last-child { text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ts-rows tr:last-child > * { border-bottom: 0; }
.ts-rows small { display: block; margin-left: 1.3rem; color: var(--muted); }
.ts-dot { display: inline-block; width: 12px; height: 12px; border-radius: 2px; margin-right: 0.55rem; box-shadow: 0 0 0 1px #ffffff66; }

/* Links with a round yellow arrow: homepage and Explore */
.ts-place b { font-family: "Schibsted Grotesk", sans-serif; font-size: 1.3rem; letter-spacing: -0.02em; }
.ts-place p { margin: 0.2rem 0 0; color: var(--muted); }
[class*="st-key-place_"] { border-top: 1px solid var(--line); padding: 1.1rem 0 0.6rem; }
[class*="st-key-go_"] a { background: none; padding: 0; flex-direction: row-reverse; justify-content: flex-end; gap: 0.6rem; }
[class*="st-key-go_"] a p { font-family: "Schibsted Grotesk", sans-serif; font-size: 1.45rem; font-weight: 700; letter-spacing: -0.02em; color: #fff; }
[class*="st-key-go_"] a [data-testid="stIconMaterial"] { color: #07090c; background: var(--mark); border-radius: 50%;
  font-size: 1.05rem; flex: none; width: 1.65rem; min-width: 1.65rem; height: 1.65rem; display: grid; place-items: center; transition: transform .2s; }
[class*="st-key-go_"] a:hover [data-testid="stIconMaterial"] { transform: translateX(5px); }

/* Footer */
.st-key-footer { margin-top: 5rem; padding: 2.5rem 0 2rem; border-top: 1px solid var(--line); font-size: 0.95rem; }
.st-key-footer h4 { font-size: 0.98rem; margin: 0 0 0.6rem; padding: 0; font-weight: 650; }
.st-key-footer p, .st-key-footer li { color: var(--muted); font-size: 0.95rem; line-height: 1.6; }
.st-key-footer ul { list-style: none; margin: 0; padding: 0; }
.st-key-footer li { margin: 0; padding: 0.12rem 0; }
.st-key-footer_links { gap: 0.25rem; margin-top: -0.6rem; }
.st-key-footer_links a { padding: 0.12rem 0; background: none; }
.st-key-footer_links a:hover p { text-decoration: underline; }
.ts-copy { border-top: 1px solid var(--line); padding-top: 1.2rem; }

@media (max-width: 768px) {
  .st-key-nav_start { display: none; }
  .stMainBlockContainer { padding-top: 5rem; }
  .ts-lead { grid-template-columns: 1fr; }
  ol.ts-steps.ts-steps { grid-template-columns: 1fr; gap: 1.6rem; }
  li.ts-step.ts-step { padding: 0 0 0 3.6rem; }
  .ts-step span { position: absolute; left: 0; top: 0; }
  .ts-step::before { top: 0; bottom: -1.6rem; left: 19px; right: auto; width: 2px; height: auto; }
  .ts-step:last-child::before { display: none; }
  .ts-classes { grid-template-columns: 1fr 1fr; gap: 1.8rem 1rem; }
}
</style>
"""

# Only on the homepage: the full-window Earth with the title on top of it.
HOME_CSS = """
<style>
.stApp { --side: max(1.25rem, calc((100vw - 1240px) / 2)); }
.stMainBlockContainer { max-width: none; padding: 3.75rem 0 0; }
.stMainBlockContainer > [data-testid="stVerticalBlock"] { gap: 0; }
.st-key-hero { position: relative; min-height: max(620px, calc(100dvh - 3.75rem)); background: #05070a; overflow: hidden; }
.st-key-hero_earth { position: absolute; inset: 0; pointer-events: none; }
.st-key-hero_earth * { position: static; }
.st-key-hero_earth iframe { position: absolute; inset: 0; width: 100%; height: 100% !important; }
.st-key-hero_text { position: absolute; inset: 0; z-index: 1; padding: 0 var(--side) 2.2rem; justify-content: flex-end; gap: 1.4rem;
  background: linear-gradient(90deg, #05070ae6 0%, #05070a99 34%, transparent 62%), linear-gradient(0deg, #05070af2 0%, #05070a99 22%, transparent 44%); }
.st-key-hero h1 { font-size: clamp(3rem, min(7.6vw, 14.5vh), 6.8rem); line-height: 0.95; font-weight: 800; letter-spacing: -0.045em; color: #fff; padding: 0 0 0.5rem; max-width: 11ch; }
.st-key-hero p { font-size: 1.2rem; line-height: 1.55; color: #dfe6ea; max-width: 34rem; }
.st-key-hero_start { margin: 0.4rem 0 1.6rem; }
.st-key-hero_start a, .st-key-cta_start a { background: var(--mark); border-radius: 6px; padding: 0.85rem 1.6rem; }
.st-key-hero_start a p, .st-key-cta_start a p { color: #07090c; font-weight: 700; font-size: 1.1rem; }
.st-key-hero_start a:hover, .st-key-cta_start a:hover { background: #fff; }
.st-key-hero a:focus-visible, .st-key-cta_start a:focus-visible { outline: 3px solid #fff; outline-offset: 3px; }
[class*="st-key-hero_link_"] { border-top: 1px solid #ffffff80; padding-top: 0.9rem; gap: 0.35rem; }
[class*="st-key-hero_link_"] small { color: #c3cdd4; font-size: 0.98rem; }
[class*="st-key-band_dark_end"] { background: linear-gradient(90deg, #07090c 8%, #07090ccc 50%, #07090c55), url("app/static/earth.webp") 70% 34% / 260% auto; }
.st-key-band_dark_end h2 { font-size: clamp(2.3rem, 5.6vw, 4.6rem); line-height: 1; font-weight: 800; max-width: 14ch; padding: 0; }
.st-key-footer { margin: 0; padding-left: var(--side); padding-right: var(--side); }
@media (max-width: 768px) {
  .st-key-hero_text { position: relative; padding-top: 46vh; background: linear-gradient(0deg, #05070a 45%, transparent 80%); }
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


def visible_pages() -> dict:
    """The pages in the menu. "My analyses" is only there when sign-in is switched on."""
    if not accounts.enabled():
        return PAGE_TITLES
    return {**dict(list(PAGE_TITLES.items())[:2]), ANALYSES: "My analyses", **PAGE_TITLES}


def show_header(page_name: str) -> None:
    """Page styles, logo and the Open workspace button in the top bar."""
    st.html(CSS)
    with st.container(key="scripts"):
        st.html(CLOSE_MENU.replace("PAGE_NAME", page_name), unsafe_allow_javascript=True)
    st.logo(str(STATIC_DIR / "logo_light.svg"), size="large")
    if page_name != PAGE_TITLES[WORKSPACE]:
        with st.container(key="nav_start"):
            st.page_link(WORKSPACE, label="Open workspace")
    if accounts.enabled():  # the account, or the way to sign in, on every page
        user = accounts.current_user()
        name = ((user["name"] or user["email"]).split() or ["My account"])[0][:14] if user else "Log in / Sign up"
        with st.container(key="nav_account_map" if page_name == PAGE_TITLES[WORKSPACE] else "nav_account"):
            st.page_link(ANALYSES, label=name, icon=":material/account_circle:")
        if not user:
            show_welcome(page_name)


def show_welcome(page_name: str) -> None:
    """Invite a guest to sign in: once per visit, on the first page, before any area is drawn."""
    first_page = st.session_state.setdefault("welcome_page", page_name)
    if first_page != page_name or page_name == "My analyses" or st.session_state.get("aoi"):
        st.session_state["welcome_page"] = "closed"
        return
    with st.container(key="welcome"):
        st.html("<h3>Welcome to TerraScope</h3><p>Sign in with Google to save your analyses and the areas you "
                "looked at. A new account is made the first time.</p>")
        st.button("Log in / Sign up with Google", type="primary", width="stretch", on_click=st.login, key="welcome_login")
        st.button("Continue as guest", width="stretch", key="welcome_guest",
                  on_click=lambda: st.session_state.update(welcome_page="closed"))


def show_footer() -> None:
    with st.container(key="footer"):
        about, links, abilities, project = st.columns([1.7, 0.8, 1.2, 1.4], gap="large")
        about.html(f"<h4>{APP_TITLE}</h4><p>{TAGLINE}</p>")
        with links:
            st.html("<h4>Pages</h4>")
            with st.container(key="footer_links"):
                for page, title in visible_pages().items():
                    st.page_link(page, label=title)
                st.page_link(PRIVACY, label="Privacy")
        abilities.html("<h4>What it does</h4><ul><li>Image comparison</li><li>Change detection</li>"
                       "<li>Area measurement</li><li>Environmental indicators</li><li>Two-year forecast</li><li>PDF reports</li></ul>")
        project.html("<h4>Project</h4><p>A hackathon project by a team of four, designed for free "
                     "Sentinel-2 satellite images.</p><p>Earth image: NASA Blue Marble. "
                     "Map data: OpenStreetMap contributors.</p>")
        st.html(f'<p class="ts-copy">© {date.today().year} {APP_TITLE}</p>')


def use_full_screen(has_result: bool = False) -> None:
    """The workspace: the map fills the window and a bar with all controls sits below it."""
    st.html(f"<style>.stApp {{ --dock: {'15.2rem' if has_result else '7.6rem'}; }}</style>" + """<style>
      .stMainBlockContainer { max-width: none; padding: 3.75rem 0 0; }
      .stMainBlockContainer > [data-testid="stVerticalBlock"] { gap: 0; }
      .st-key-dock { background: #0b0f13; border-top: 1px solid #222b34; padding: 0.9rem 1.4rem; gap: 0.9rem; min-height: calc(var(--dock) + var(--badge, 0rem)); }
      .stApp .st-key-dock { padding-bottom: calc(0.9rem + var(--badge, 0rem)); }
      .st-key-dock [data-testid="stWidgetLabel"] p { font-size: 0.85rem; color: #a9b4bd; }
      .st-key-dock [role="radiogroup"] { display: grid; grid-template-columns: auto auto; gap: 0.1rem 1rem; }
      .st-key-dock [role="radiogroup"]:has(> :nth-child(3):last-child) { grid-template-columns: auto; }  /* three choices: one below the other */
      .st-key-dock [role="radiogroup"] p, .st-key-dock button p { white-space: nowrap; }
      @media (min-width: 769px) and (max-width: 1400px) {  /* smaller text, so nothing is cut off */
        .st-key-dock { padding-left: 1rem; padding-right: 1rem; }
        .st-key-dock [role="radiogroup"] { gap: 0.1rem 0.6rem; }
        .st-key-dock [role="radiogroup"] p { font-size: 0.88rem; }
        .st-key-dock [data-testid="stDateInput"] * { font-size: 0.82rem; }
        .st-key-dock [data-testid="stDateInput"] [data-testid="stIconMaterial"], .st-key-dock [data-testid="stDateInput"] svg { display: none; }
        .st-key-dock button { padding-left: 0.6rem; padding-right: 0.6rem; }
        .st-key-dock button [data-testid="stIconMaterial"] { display: none; }
      }
      @media (min-width: 769px) and (max-width: 1180px) {
        .st-key-dock [role="radiogroup"] { gap: 0.1rem 0.2rem; }
        .st-key-dock [role="radiogroup"] p { font-size: 0.8rem; }
        .st-key-dock [data-testid="stDateInput"] * { font-size: 0.73rem; }
        .st-key-dock [data-testid="stDateInput"] [data-baseweb] > div, .st-key-dock [data-testid="stDateInput"] [role="group"] { padding-left: 0.35rem; padding-right: 0.2rem; }
        .st-key-dock button { padding-left: 0.3rem; padding-right: 0.3rem; }
        .st-key-dock button p { font-size: 0.86rem; overflow: visible; }
        .st-key-dock button span:has(> [data-testid="stIconMaterial"]) { display: none; }
        .ts-numbers { gap: 1rem; } .ts-numbers dd { font-size: 1.3rem !important; }
        .st-key-dock .ts-dock-text { font-size: 0.85rem; }
      }
      .ts-dock-text { margin: 0; line-height: 1.5; color: #a9b4bd; font-size: 0.95rem; }
      .ts-dock-text b { color: #fff; font-size: 1.15rem; font-family: "Schibsted Grotesk", sans-serif; }
      .st-key-short_result { border-top: 1px solid #222b34; padding-top: 0.9rem; }
      .st-key-short_result a[href="#full-result"] { display: block; text-align: center; background: #fff; color: #07090c; font-weight: 650; text-decoration: none; padding: 0.45rem; border-radius: 6px; }
      .st-key-short_result a[href="#full-result"]:hover { background: var(--mark); }
      .ts-numbers { display: flex; gap: 1.8rem; margin: 0; }
      .ts-dock-text span { white-space: nowrap; }
      .ts-numbers dt { font-size: 0.85rem; color: #a9b4bd; white-space: nowrap; } .ts-numbers dd { margin: 0; font-size: 1.5rem; font-weight: 750; font-family: "Schibsted Grotesk", sans-serif; letter-spacing: -0.02em; white-space: nowrap; }
      .ts-bar { display: flex; height: 16px; border-radius: 4px; overflow: hidden; gap: 2px; margin-bottom: 0.6rem; }
      .ts-bar i { min-width: 3px; }
      .ts-bar-names { display: flex; flex-wrap: wrap; gap: 0.2rem 1.3rem; margin: 0; font-size: 0.93rem; }
      .ts-bar-names b { margin-left: 0.35rem; }
      .st-key-progress { position: fixed; z-index: 999; left: 50%; bottom: calc(var(--dock) + var(--badge, 0rem) + 1.5rem); transform: translateX(-50%); width: min(440px, 92vw); background: #0b0f13; border-radius: 8px; box-shadow: 0 12px 50px #000c; }
      .st-key-results { max-width: 1240px; margin: 0 auto; padding: 3rem 1.5rem 4rem; scroll-margin-top: 4rem; }
      .st-key-results h2 { scroll-margin-top: 5rem; }
      @media (max-width: 768px) { .st-key-dock { padding: 1rem; } .ts-numbers { flex-wrap: wrap; gap: 0.6rem 1.4rem; } }
    </style>""")


def change_bar(result: dict) -> str:
    """One bar: how the changed area is divided over the categories."""
    analysis = result["analysis"]
    found = [c for c in CHANGE_CLASS_IDS if c not in result["changes"]["skipped_categories"] and analysis["area_ha"][c] > 0]
    if not found:
        return '<p class="ts-dock-text">No change was found in this area.</p>'
    bar = "".join(f'<i style="background:{CLASS_COLORS[c]};flex:{analysis["area_ha"][c]:.2f}"></i>' for c in found)
    names = "".join(f"<span>{color_dot(c)}<b>{analysis['area_ha'][c]:,.1f} ha</b></span>" for c in found)
    return f'<div class="ts-bar">{bar}</div><p class="ts-bar-names">{names}</p>'


def use_full_width() -> None:
    """The homepage: sections as wide as the window."""
    st.html(HOME_CSS)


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
