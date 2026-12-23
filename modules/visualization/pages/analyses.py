"""My analyses: the private page of a signed-in user, with saved results and recently viewed areas."""
from datetime import date, datetime, timedelta, timezone
from html import escape

import streamlit as st

from config.settings import CHANGE_CLASS_IDS, CLASSES
from modules.integration import accounts, imagery
from modules.integration.datasets import DRAW, period_label
from modules.visualization import theme


def show_sign_in() -> None:
    st.markdown("Sign in to keep your analyses and the areas you looked at. Only you can see your list. You can use TerraScope without an account too.")
    st.button("Sign in with Google", type="primary", on_click=st.login)
    st.caption("Sign in before you start an analysis: the page loads again, so an open result is lost. "
               "We save a number for your account, the areas you draw, the dates and the results. "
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


def show_area(row: dict) -> None:
    """Put the area on the map without starting an analysis."""
    st.session_state.update({"aoi": row["geometry"], "image_source": DRAW,
                             "focus": {"id": f"recent {row['id']}", "bounds": bounds_of(row["geometry"])}})
    st.session_state.pop("analysis", None)


def bounds_of(geometry: dict) -> list:
    west, south, east, north = imagery.area_details(geometry)["bbox"]
    return [[south, west], [north, east]]


def day_text(moment: str) -> str:
    """The date and time in India."""
    return f"{datetime.fromisoformat(moment).astimezone(timezone(timedelta(hours=5, minutes=30))):%d %b %Y, %H:%M}"


def show_recent(user: dict, row: dict) -> None:
    (south, west), (north, east) = bounds_of(row["geometry"])
    with st.container(border=True):
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.html(f"<b>{row['area_ha']:,.0f} ha near {(south + north) / 2:.4f}, {(west + east) / 2:.4f}</b><br>"
                  f"Viewed on {day_text(row['created_at'])}")
        if right.button("Show on map", key=f"show_{row['id']}", width="stretch"):
            show_area(row)
            st.switch_page(theme.WORKSPACE)
        if right.button("Remove", key=f"remove_{row['id']}", width="stretch"):
            accounts.delete_rows(user, "recent_areas", row["id"])
            st.rerun()


def show_row(user: dict, row: dict) -> None:
    before = period_label(date.fromisoformat(row["before_start"]), date.fromisoformat(row["before_end"]))
    after = period_label(date.fromisoformat(row["after_start"]), date.fromisoformat(row["after_end"]))
    parts = ", ".join(f"{CLASSES[number]} {row['categories'].get(str(number), 0):,.1f} ha" for number in CHANGE_CLASS_IDS
                      if row["categories"].get(str(number)))
    with st.container(border=True):
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.html(f"<b>{escape(row['area_name'])}</b><br>{before} compared with {after}<br>"
                  f"<b>{row['changed_ha']:,.1f} ha changed</b> ({row['changed_percent']:.2f}% of {row['area_ha']:,.0f} ha)<br>"
                  f"{parts or 'No change found'}<br>Saved on {day_text(row['created_at'])}")
        if right.button("Open again", key=f"open_{row['id']}", width="stretch", type="primary"):
            open_again(row)
            st.switch_page(theme.WORKSPACE)
        if right.button("Delete", key=f"delete_{row['id']}", width="stretch"):
            accounts.delete_rows(user, "analyses", row["id"])
            st.rerun()


def show_profile(user: dict) -> None:
    rows, recent = accounts.list_rows(user), accounts.list_rows(user, "recent_areas")
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.html(f"<b>{escape(user['name'])}</b><br>{escape(user['email'])}")
    right.button("Sign out", on_click=st.logout, width="stretch")
    first, second, third = st.columns(3)
    first.metric("Saved analyses", len(rows))
    second.metric("Recently viewed areas", len(recent))
    third.metric("Changed land in saved analyses", f"{sum(row['changed_ha'] for row in rows):,.1f} ha")

    results, areas = st.tabs(["Saved analyses", "Recently viewed areas"])
    with results:
        if not rows:
            st.info("Nothing is saved yet. Draw an area in the workspace and run an analysis. It is saved by itself.")
        for row in rows:
            show_row(user, row)
    with areas:
        if not recent:
            st.info("No areas yet. Every area you draw on the map appears here.")
        for row in recent:
            show_recent(user, row)
    if rows or recent:
        with st.expander("Delete all my data"):
            st.write("This deletes every saved analysis and every viewed area of your account. It cannot be undone.")
            if st.button("Delete everything", disabled=not st.checkbox("Yes, I am sure")):
                for table in accounts.LIMITS:
                    accounts.delete_rows(user, table)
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
