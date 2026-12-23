"""My analyses: sign in with Google, see saved results, open or delete them."""
from datetime import date, datetime
from html import escape

import streamlit as st

from config.settings import CHANGE_CLASS_IDS, CLASSES
from modules.integration import accounts
from modules.integration.datasets import DRAW, period_label
from modules.visualization import theme


def show_sign_in() -> None:
    st.markdown("Sign in to keep your analyses and open them again later. You can use TerraScope without an account too.")
    st.button("Sign in with Google", type="primary", on_click=st.login)
    st.caption("Sign in before you start an analysis: the page loads again, so an open result is lost. "
               "We save a number for your account, the areas you analyse, the dates and the results. "
               "We do not save your name, your email or your password.")
    st.page_link(theme.PRIVACY, label="Privacy: what we save and how to delete it")


def open_again(row: dict) -> None:
    """Put the saved area and dates back on the map, and start the analysis."""
    day = date.fromisoformat
    st.session_state.update({
        "aoi": row["geometry"], "image_source": DRAW, "service": row["service"], "study_name": row["area_name"],
        "before_period": (day(row["before_start"]), day(row["before_end"])),
        "after_period": (day(row["after_start"]), day(row["after_end"])), "run_again": True})
    for old in ("analysis", "focus"):
        st.session_state.pop(old, None)


def show_row(user: dict, row: dict) -> None:
    before = period_label(date.fromisoformat(row["before_start"]), date.fromisoformat(row["before_end"]))
    after = period_label(date.fromisoformat(row["after_start"]), date.fromisoformat(row["after_end"]))
    parts = ", ".join(f"{CLASSES[number]} {row['categories'].get(str(number), 0):,.1f} ha" for number in CHANGE_CLASS_IDS
                      if row["categories"].get(str(number)))
    with st.container(border=True):
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.html(f"<b>{escape(row['area_name'])}</b><br>{before} compared with {after}<br>"
                  f"<b>{row['changed_ha']:,.1f} ha changed</b> ({row['changed_percent']:.2f}% of {row['area_ha']:,.0f} ha)<br>"
                  f"{parts or 'No change found'}<br>Saved on {datetime.fromisoformat(row['created_at']):%d %b %Y}")
        if right.button("Open again", key=f"open_{row['id']}", width="stretch", type="primary"):
            open_again(row)
            st.switch_page(theme.WORKSPACE)
        if right.button("Delete", key=f"delete_{row['id']}", width="stretch"):
            accounts.delete_analyses(user, row["id"])
            st.rerun()


def show_profile(user: dict) -> None:
    rows = accounts.list_analyses(user)
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.html(f"<b>{escape(user['name'])}</b><br>{escape(user['email'])}")
    right.button("Sign out", on_click=st.logout, width="stretch")
    first, second = st.columns(2)
    first.metric("Saved analyses", len(rows))
    second.metric("Changed land in them", f"{sum(row['changed_ha'] for row in rows):,.1f} ha")
    if not rows:
        st.info("Nothing is saved yet. Draw an area in the workspace and run an analysis. It is saved by itself.")
        return
    for row in rows:
        show_row(user, row)
    with st.expander("Delete all my data"):
        st.write("This deletes every saved analysis of your account. It cannot be undone.")
        if st.button("Delete everything", disabled=not st.checkbox("Yes, I am sure")):
            accounts.delete_analyses(user)
            st.rerun()


st.title("My analyses")
person = accounts.current_user()
if not accounts.enabled():
    st.info("Sign-in is not switched on in this copy of the app.")
elif person is None:
    show_sign_in()
else:
    try:
        show_profile(person)
    except accounts.AccountError as problem:
        st.error(str(problem))
