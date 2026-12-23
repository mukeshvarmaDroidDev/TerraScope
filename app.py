"""TerraScope: starts the app and shows the page the user chose.

Start it with: python -m streamlit run app.py
"""
import streamlit as st

from config.settings import APP_TITLE
from modules.visualization import theme

st.set_page_config(page_title=APP_TITLE, page_icon=str(theme.STATIC_DIR / "logo_mark.png"), layout="wide")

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
