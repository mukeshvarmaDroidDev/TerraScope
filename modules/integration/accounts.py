"""Google sign-in and the saved analyses of a user (Supabase, a PostgreSQL database).

This part is optional. Without its keys in the private settings, enabled() is False,
the page "My analyses" is hidden, and everything else works as before.

Only this server talks to the database. The key never reaches the browser, and every
request below names the signed-in user, so nobody can see another person's list.
The table is created with docs/supabase_setup.sql.
"""
import hashlib
import json
import os

import requests
import streamlit as st

LIMIT = 100  # the newest analyses that are shown
TABLE = "/rest/v1/analyses"


class AccountError(Exception):
    """The saved analyses are not available. The message is safe to show to the user."""


def enabled() -> bool:
    """True if this copy of the app has the keys for sign-in and for the database."""
    if not (os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_KEY")):
        return False
    try:
        return "auth" in st.secrets
    except Exception:  # there is no settings file at all
        return False


def current_user() -> dict | None:
    """Who is signed in: {"id", "name", "email"}, or None for a guest."""
    if not enabled() or not st.user.get("is_logged_in"):
        return None
    number = st.user.get("sub")  # Google's fixed number for this account; an email can change
    return {"id": number, "name": st.user.get("name") or "", "email": st.user.get("email") or ""} if number else None


def _request(method: str, params: dict, **options):
    key = os.environ["SUPABASE_KEY"]
    headers = {"apikey": key, **options.pop("headers", {})}
    if key.startswith("eyJ"):  # the older kind of key is needed in both headers
        headers["Authorization"] = f"Bearer {key}"
    try:
        answer = requests.request(method, os.environ["SUPABASE_URL"].rstrip("/") + TABLE, params=params,
                                  headers=headers, timeout=8, **options)
        answer.raise_for_status()
        return answer.json() if answer.content else []
    except (requests.RequestException, ValueError) as error:  # never show the address or the key
        raise AccountError(f"The saved analyses are not available right now ({type(error).__name__}).") from None


def save_analysis(user: dict, name: str, inputs: dict, area_ha: float, analysis: dict) -> None:
    """Save one result. The same area and dates replace the older entry.

    inputs   area (GeoJSON), before and after (two days each), service
    """
    periods = [str(day) for period in (inputs["before"], inputs["after"]) for day in period]
    code = hashlib.sha256(json.dumps([inputs["area"], periods], sort_keys=True).encode()).hexdigest()
    changed = sum(share for number, share in analysis["percent"].items() if number != 0)
    row = {"user_id": user["id"], "code": code, "area_name": name[:80], "geometry": inputs["area"],
           "before_start": periods[0], "before_end": periods[1], "after_start": periods[2], "after_end": periods[3],
           "service": inputs["service"], "area_ha": round(area_ha, 1),
           "changed_ha": round(analysis["total_changed_ha"], 1), "changed_percent": round(changed, 2),
           "categories": {str(number): round(value, 1) for number, value in analysis["area_ha"].items()}}
    _request("POST", {"on_conflict": "user_id,code"}, json=row,
             headers={"Prefer": "resolution=merge-duplicates,return=minimal"})


def list_analyses(user: dict) -> list[dict]:
    """The saved analyses of this user, newest first."""
    return _request("GET", {"user_id": f"eq.{user['id']}", "order": "created_at.desc", "limit": LIMIT})


def delete_analyses(user: dict, number: str | None = None) -> None:
    """Delete one analysis, or all of this user."""
    _request("DELETE", {"user_id": f"eq.{user['id']}", **({"id": f"eq.{number}"} if number else {})})
