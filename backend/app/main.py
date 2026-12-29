"""The TerraScope API. Start it with: python -m uvicorn backend.app.main:app --reload"""
from typing import Literal
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from config.settings import CLASS_COLORS, CLASSES
from modules.integration import imagery

app = FastAPI(title="TerraScope API", version="0.1.0")

Position = tuple[float, float]

class Area(BaseModel):
    """A drawn shape in GeoJSON format."""
    type: Literal["Polygon"]
    coordinates: list[list[Position]] = Field(min_length=1, max_length=1)

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/categories")
def categories():
    return [{"id": number, "name": name, "color": CLASS_COLORS.get(number)} for number, name in CLASSES.items()]

@app.post("/api/areas/measure")
def measure_area(area: Area):
    ring = area.coordinates[0]
    if len(ring) < 4 or ring[0] != ring[-1]:
        raise HTTPException(422, "The shape must be closed and have at least 3 corners.")
    if any(abs(lon) > 180 or abs(lat) > 85 for lon, lat in ring):
        raise HTTPException(422, "Longitude must be -180 to 180 and latitude -85 to 85.")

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
