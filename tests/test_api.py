"""Tests for the API. They call it without starting a server."""
import os
import time

import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.windows import Window

from backend.app import analyses
from backend.app.main import app
from make_test_data import make_test_data
from modules.integration import imagery

client = TestClient(app)
CORNERS = [[83.3573, 17.7801], [83.3878, 17.7801], [83.3878, 17.8050], [83.3573, 17.8050]]
CLOSED = [*CORNERS, CORNERS[0]]


def measure(ring):
    return client.post("/api/areas/measure", json={"type": "Polygon", "coordinates": [ring]})


def test_server_is_alive():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_every_category_has_a_name():
    found = client.get("/api/categories").json()
    assert [item["id"] for item in found] == [0, 1, 2, 3, 4, 5, 255]
    assert all(item["name"] for item in found)


def test_area_is_measured():
    answer = measure(CLOSED)
    assert answer.status_code == 200
    assert 885 < answer.json()["area_ha"] < 897
    assert answer.json()["problem"] is None


def test_wrong_shapes_are_refused():
    assert measure(CORNERS).status_code == 422
    assert measure([[200, 95], [201, 95], [201, 96], [200, 95]]).status_code == 422


def test_tiny_area_explains_the_problem():
    tiny = [[83.0, 17.0], [83.0001, 17.0], [83.0001, 17.0001], [83.0, 17.0]]
    assert "too small" in measure(tiny).json()["problem"]


def test_places_are_found(monkeypatch):
    town = {"name": "Town", "bounds": [[17.6, 83.1], [17.8, 83.4]]}
    monkeypatch.setattr(imagery, "search_places", lambda text: (town,))
    assert client.get("/api/places", params={"q": "Town"}).json() == [town]
    assert client.get("/api/places", params={"q": "T"}).status_code == 422


def test_place_service_failure_is_explained(monkeypatch):
    def fail(text):
        raise imagery.ImageryError("The online service did not answer.")
    monkeypatch.setattr(imagery, "search_places", fail)
    answer = client.get("/api/places", params={"q": "Town"})
    assert answer.status_code == 503
    assert "did not answer" in answer.json()["detail"]


def ask(area=CLOSED, before=("2019-01-01", "2019-02-28"), after=("2024-01-01", "2024-02-28")):
    return client.post("/api/analyses", json={
        "area": {"type": "Polygon", "coordinates": [area]},
        "before": {"start": before[0], "end": before[1]}, "after": {"start": after[0], "end": after[1]}})


def finish(number):
    for _ in range(600):
        answer = client.get(f"/api/jobs/{number}").json()
        if answer["status"] != "running":
            return answer
        time.sleep(0.1)
    raise AssertionError("The analysis did not finish")


def test_analysis_runs_in_the_background(monkeypatch):
    folder = make_test_data()  # drawn patterns, not satellite images
    monkeypatch.setattr(imagery, "download_pair", lambda *details: {
        "before_path": folder / "before_aligned.tif", "after_path": folder / "after_aligned.tif", "details": {}})
    monkeypatch.setattr(imagery, "get_farmland", lambda *details: folder / "cropland.tif")
    answer = ask()
    assert answer.status_code == 202
    job = finish(answer.json()["id"])
    assert job["error"] is None
    result = job["result"]
    assert [change["id"] for change in result["changes"]] == [1, 2, 3, 4, 5]
    assert result["total_ha"] == pytest.approx(sum(change["area_ha"] for change in result["changes"] if change["id"] != 3))
    assert result["total_ha"] > 0
    assert result["before"] == {"start": "2019-01-01", "end": "2019-02-28"}
    assert result["photos"]["after"].startswith("/api/pictures/")
    report = client.get(f"/api/analyses/{result['id']}/report")
    assert report.headers["content-type"] == "application/pdf"
    assert report.content.startswith(b"%PDF")


def test_smallest_area_gives_a_result_and_a_report(monkeypatch, tmp_path):
    folder = make_test_data()
    for name in ("before_aligned", "after_aligned", "cropland"):  # 10 x 10 pixels: 0.1 x 0.1 km
        with rasterio.open(folder / f"{name}.tif") as src:
            part = Window(100, 100, 10, 10)
            profile = {**src.profile, "width": 10, "height": 10, "transform": src.window_transform(part)}
            for unused in ("blockxsize", "blockysize", "tiled"):
                profile.pop(unused, None)
            with rasterio.open(tmp_path / f"{name}.tif", "w", **profile) as dst:
                dst.write(src.read(window=part))
                dst.descriptions = src.descriptions
    monkeypatch.setattr(imagery, "download_pair", lambda *details: {
        "before_path": tmp_path / "before_aligned.tif", "after_path": tmp_path / "after_aligned.tif", "details": {}})
    monkeypatch.setattr(imagery, "get_farmland", lambda *details: tmp_path / "cropland.tif")
    small = [[83.2, 17.6], [83.20095, 17.6], [83.20095, 17.60091], [83.2, 17.60091], [83.2, 17.6]]
    job = finish(ask(area=small).json()["id"])
    assert job["error"] is None
    assert client.get(f"/api/analyses/{job['result']['id']}/report").content.startswith(b"%PDF")


def test_failed_download_is_explained(monkeypatch):
    def fail(*details):
        raise imagery.ImageryError("No clear images were found.")
    monkeypatch.setattr(imagery, "download_pair", fail)
    job = finish(ask().json()["id"])
    assert (job["status"], job["error"]) == ("failed", "No clear images were found.")


def test_wrong_periods_are_refused():
    assert ask(before=("2024-01-01", "2024-02-28"), after=("2019-01-01", "2019-02-28")).status_code == 422
    assert ask(before=("2010-01-01", "2010-02-28")).status_code == 422
    assert ask(after=("2024-01-01", "2999-01-01")).status_code == 422
    assert client.get("/api/jobs/unknown").status_code == 404


def test_suggested_periods_are_in_order():
    found = client.get("/api/periods").json()
    assert found["first"] <= found["before"]["start"] < found["before"]["end"] < found["after"]["start"] < found["after"]["end"]


def test_history_lists_every_month(monkeypatch):
    row = {"month": "2019-01", "vegetation_ha": 5.0, "water_ha": None, "built_bare_ha": 2.0, "rain_mm": None}
    monkeypatch.setattr(imagery, "get_history", lambda *details: {"rows": [row], "source": "Test", "saved": True})
    answer = client.post("/api/histories", json={"area": {"type": "Polygon", "coordinates": [CLOSED]}})
    job = finish(answer.json()["id"])
    assert job["result"]["months"] == [
        {"month": "2019-01", "vegetation_ha": 5.0, "water_ha": None, "built_bare_ha": 2.0}]


def test_unknown_report_is_refused():
    assert client.get("/api/analyses/unknown/report").status_code == 404


def test_a_drawn_line_is_not_an_area():
    line = [[83.0, 17.0], [83.05, 17.05], [83.02, 17.02], [83.0, 17.0]]
    assert "too thin" in measure(line).json()["problem"]


def test_a_busy_server_says_so(monkeypatch):
    monkeypatch.setattr(analyses, "jobs", {str(number): {"status": "running"} for number in range(5)})
    answer = ask()
    assert answer.status_code == 429
    assert "busy" in answer.json()["detail"]


def test_only_an_online_server_removes_old_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(analyses.settings, "PROCESSED_DIR", tmp_path)
    for age in range(4):
        (tmp_path / f"run{age}").mkdir()
        os.utime(tmp_path / f"run{age}", (1000 - age, 1000 - age))
    (tmp_path / "history.csv").write_text("kept")
    analyses.remove_old_folders()
    assert len(list(tmp_path.iterdir())) == 5
    monkeypatch.setattr(analyses, "KEEP_FOLDERS", 2)
    analyses.remove_old_folders()
    assert sorted(item.name for item in tmp_path.iterdir()) == ["history.csv", "run0", "run1"]


def test_pages_are_never_remembered_by_the_browser():
    assert client.get("/docs").headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/api/health").headers
