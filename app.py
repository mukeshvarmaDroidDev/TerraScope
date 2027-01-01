"""TerraScope: starts the app and shows the page the user chose.

Start it with: python -m streamlit run app.py
"""
import streamlit as st

from config.settings import APP_TITLE
from modules.visualization import theme

st.set_page_config(page_title=APP_TITLE, page_icon=str(theme.STATIC_DIR / "logo_mark.png"), layout="wide")

# Online, this first version only points to the new website. "?old=1" still opens it, and so does a local start.
NEW_WEBSITE = "https://terrascope-india.onrender.com"
if "old" in st.query_params:
    st.session_state["old_version"] = True
if ".streamlit.app" in (st.context.url or "") and not st.session_state.get("old_version"):
    _, middle, _ = st.columns([1, 2, 1])
    with middle:
        st.image(str(theme.STATIC_DIR / "logo_mark.png"), width=150)
        st.title("TerraScope has a new website")
        st.write("Draw an area on the map and see how the land changed between two dates, using free satellite images.")
        st.link_button("Open TerraScope", NEW_WEBSITE, type="primary")
        st.link_button("See an example", f"{NEW_WEBSITE}/#example")
        st.caption("You can still open [the first version](?old=1), with the forecast and image upload.")
    st.stop()

# Streamlit forgets a widget's value when its page closes. Saving it again keeps
# the user's choice while they visit other pages.
for key in ("image_source", "study_area", "before_period", "after_period", "service", "study_name"):
    if key in st.session_state:
        st.session_state[key] = st.session_state[key]

pages = [st.Page(path, title=title, default=path == theme.WORKSPACE) for path, title in theme.visible_pages().items()]
pages.append(st.Page(theme.PRIVACY, title="Privacy", visibility="hidden"))  # the link is at the bottom of each page
current_page = st.navigation(pages, position="top")

theme.show_header(current_page.title)
current_page.run()
if current_page.title != theme.PAGE_TITLES[theme.WORKSPACE]:  # the map uses the whole window
    theme.show_footer()
