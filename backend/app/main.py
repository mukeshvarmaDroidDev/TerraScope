"""The TerraScope API. Start it with: python -m uvicorn backend.app.main:app --reload"""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from backend.app import analyses
from backend.app.models import Area
from config.settings import CLASS_COLORS, CLASSES
from modules.integration import imagery
from modules.visualization.images import PICTURE_DIR

app = FastAPI(title="TerraScope API", version="0.1.0")

app.include_router(analyses.router)


@app.middleware("http")
async def always_newest_page(request, call_next):
    """Browsers must ask for the page again, or visitors keep an old version after an update."""
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/api/pictures", StaticFiles(directory=PICTURE_DIR, check_dir=False))


@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/categories")
def categories():
    return [{"id": number, "name": name, "color": CLASS_COLORS.get(number)} for number, name in CLASSES.items()]

@app.post("/api/areas/measure")
def measure_area(area: Area):
    details = imagery.area_details(area.model_dump())
    return {**details, "pixel_size_m": imagery.pixel_size(details),
            "problem": imagery.area_problem(details)}

@app.get("/api/places")
def places(q: str = Query(min_length=2, max_length=100)):
    """Find places by name, or read coordinates such as 17.70, 83.25."""
    try:
        return imagery.search_places(q.strip())
    except imagery.ImageryError as error:
        raise HTTPException(503, str(error)) from error


# Online, the API also delivers the finished website. This stays last, so it never hides an API address.
WEBSITE = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if WEBSITE.exists():
    app.mount("/", StaticFiles(directory=WEBSITE, html=True))
