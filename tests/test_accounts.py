"""Tests for sign-in and saved analyses. A small fake replaces the database."""
import json

import pytest
import requests
from streamlit.testing.v1 import AppTest

from modules.integration import accounts, datasets, imagery, pipeline, placeholders
from test_app import APP, PAGES, html_of, run_button
from make_test_data import make_test_data

SHAPE = {"type": "Polygon", "coordinates": [[[81.627, 17.248], [81.673, 17.248], [81.673, 17.292], [81.627, 17.292], [81.627, 17.248]]]}
ANNA, RAVI = {"id": "1", "name": "Anna <b>", "email": "a@example.com"}, {"id": "2", "name": "Ravi", "email": "r@example.com"}


class FakeAnswer:
    content = b"[]"

    def __init__(self, rows=(), status=200):
        self.rows, self.status = list(rows), status

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError("https://secret-address key=sb_secret_123")

    def json(self):
        return self.rows


@pytest.fixture
def database(monkeypatch):
    """Keeps rows in lists and understands the few filters that accounts.py uses."""
    tables = {"analyses": [], "recent_areas": []}

    def request(method, url, params, headers, timeout, json=None):
        assert headers["apikey"] == "sb_secret_123" and url.startswith("https://test.supabase.co/rest/v1/")
        rows = tables[url.rsplit("/", 1)[1]]
        if method == "POST":
            rows[:] = [row for row in rows if (row["user_id"], row["code"]) != (json["user_id"], json["code"])]
            rows.insert(0, {"id": f"n{len(rows)}", "created_at": "2026-12-23T04:00:00+00:00", **json})
            return FakeAnswer()
        wanted = {key: params[key][3:] for key in ("user_id", "id") if key in params}
        assert "user_id" in wanted  # every request must name the user
        found = [row for row in rows if all(row[key] == value for key, value in wanted.items())]
        if method == "DELETE":
            rows[:] = [row for row in rows if row not in found]
        return FakeAnswer(found)

    monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co/")
    monkeypatch.setenv("SUPABASE_KEY", "sb_secret_123")
    monkeypatch.setattr(accounts.requests, "request", request)
    return tables


@pytest.fixture
def signed_in(database, monkeypatch):
    monkeypatch.setattr(accounts, "enabled", lambda: True)
    monkeypatch.setattr(accounts, "current_user", lambda: ANNA)
    return database


def save(user, day="2019-01-01"):
    accounts.save_analysis(user, "Dam", {"area": SHAPE, "before": (day, "2019-02-28"), "after": ("2026-01-01", "2026-02-28"),
                                         "service": imagery.OPEN_ARCHIVE}, 100.0,
                           {"percent": {0: 90.0, 1: 10.0}, "area_ha": {0: 90.0, 1: 10.0}, "total_changed_ha": 10.0})


def test_everything_is_hidden_without_keys(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    assert not accounts.enabled() and accounts.current_user() is None
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception and "My analyses" not in html_of(app)


def test_each_user_sees_and_deletes_only_their_own(database):
    save(ANNA), save(ANNA), save(ANNA, "2019-01-05"), save(RAVI)
    assert len(accounts.list_rows(ANNA)) == 2  # the same area and dates are saved once
    number = accounts.list_rows(ANNA)[0]["id"]
    accounts.delete_rows(ANNA, "analyses", number)
    accounts.delete_rows(ANNA)
    assert accounts.list_rows(ANNA) == [] and len(accounts.list_rows(RAVI)) == 1


def test_a_database_error_never_shows_the_key(database, monkeypatch):
    monkeypatch.setattr(accounts.requests, "request", lambda *args, **options: FakeAnswer(status=401))
    with pytest.raises(accounts.AccountError) as error:
        accounts.list_rows(ANNA)
    assert "secret" not in str(error.value) and error.value.__suppress_context__


def analyse(monkeypatch, app=None):
    source = make_test_data()
    monkeypatch.setattr(pipeline, "load_function", lambda name: (getattr(placeholders, name), True))
    monkeypatch.setattr(imagery, "download_pair", lambda *args: {
        "before_path": source / "before_aligned.tif", "after_path": source / "after_aligned.tif", "details": {}, "saved": True})
    monkeypatch.setattr(imagery, "newest_image", lambda bbox: None)
    monkeypatch.setattr(imagery, "get_farmland", lambda *args: None)
    monkeypatch.setattr(imagery, "search_scenes_for", lambda *args: {"Before": [], "After": []})


def test_result_is_saved_and_can_be_opened_again(signed_in, monkeypatch):
    analyse(monkeypatch)
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["aoi"] = SHAPE
    app.run()
    run_button(app).click().run()
    assert not app.exception and len(signed_in["analyses"]) == 1
    assert "example.com" not in json.dumps(signed_in) and "Anna" not in json.dumps(signed_in)  # no name, no email

    app = AppTest.from_file(APP, default_timeout=60).run()  # a new visit
    app.switch_page(f"{PAGES}analyses.py").run()
    assert not app.exception and "Anna &lt;b&gt;" in html_of(app)
    next(button for button in app.button if button.label == "Open again").click().run()
    app.switch_page(f"{PAGES}workspace.py").run()
    assert not app.exception
    assert "analysis" in app.session_state and app.session_state["aoi"] == SHAPE and len(signed_in["analyses"]) == 1


def test_analysis_works_when_the_database_is_down(signed_in, monkeypatch):
    analyse(monkeypatch)
    monkeypatch.setattr(accounts.requests, "request", lambda *args, **options: FakeAnswer(status=500))
    app = AppTest.from_file(APP, default_timeout=60)
    app.session_state["aoi"] = SHAPE
    app.run()
    run_button(app).click().run()
    assert not app.exception and "analysis" in app.session_state


def test_privacy_page_opens_without_keys():
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.switch_page(f"{PAGES}privacy.py").run()
    assert not app.exception and "Delete your data" in html_of(app)


def test_guest_sees_the_sign_in_button(database, monkeypatch):
    monkeypatch.setattr(accounts, "enabled", lambda: True)
    monkeypatch.setattr(accounts, "current_user", lambda: None)
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.switch_page(f"{PAGES}analyses.py").run()
    assert not app.exception and [button.label for button in app.button] == ["Sign in with Google"]


def test_recent_areas_are_private_and_can_be_shown_on_the_map(signed_in):
    other = {"type": "Polygon", "coordinates": [[[83.3, 17.7], [83.4, 17.7], [83.4, 17.8], [83.3, 17.8], [83.3, 17.7]]]}
    accounts.remember_area_later(ANNA, SHAPE, 2381).join()
    accounts.remember_area_later(ANNA, SHAPE, 2381).join()  # the same area again: one entry
    accounts.remember_area(RAVI, other, 500)
    assert [row["geometry"] for row in accounts.list_rows(ANNA, "recent_areas")] == [SHAPE]

    app = AppTest.from_file(APP, default_timeout=60).run()
    app.switch_page(f"{PAGES}analyses.py").run()
    assert not app.exception and "2,381 ha near 17.2700, 81.6500" in html_of(app) and "500 ha" not in html_of(app)
    next(button for button in app.button if button.label == "Show on map").click().run()
    app.switch_page(f"{PAGES}workspace.py").run()
    assert not app.exception and app.session_state["aoi"] == SHAPE and "analysis" not in app.session_state


def test_account_is_shown_on_the_workspace_and_home(database, monkeypatch):
    monkeypatch.setattr(accounts, "enabled", lambda: True)
    for user, label in ((None, "Log in / Sign up"), (ANNA, ANNA["name"].split()[0])):
        monkeypatch.setattr(accounts, "current_user", lambda user=user: user)
        app = AppTest.from_file(APP, default_timeout=60).run()
        for page in ("workspace.py", "home.py"):
            app.switch_page(f"{PAGES}{page}").run()
            assert not app.exception
            assert label in [link.proto.label for link in app.get("page_link")]


def test_guest_is_invited_once(database, monkeypatch):
    monkeypatch.setattr(accounts, "enabled", lambda: True)
    monkeypatch.setattr(accounts, "current_user", lambda: None)
    app = AppTest.from_file(APP, default_timeout=60).run()
    app.button(key="welcome_guest").click().run()
    assert not app.exception and "welcome_guest" not in [button.key for button in app.button]
    monkeypatch.setattr(accounts, "current_user", lambda: ANNA)
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception and "welcome_guest" not in [button.key for button in app.button]
