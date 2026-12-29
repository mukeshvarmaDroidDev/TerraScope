"""Tests for the API. They call it without starting a server."""
from fastapi.testclient import TestClient

from backend.app.main import app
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
