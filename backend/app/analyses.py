"""Runs an analysis in the background, so the website never has to wait for one long answer."""
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from backend.app.models import FIRST_IMAGE, AnalysisRequest
from config import settings
from modules.integration import imagery
from modules.integration.pipeline import PipelineError, run_pipeline
from modules.visualization.images import area_pictures

router = APIRouter(prefix="/api/analyses")
workers = ThreadPoolExecutor(2)  # at most two analyses at the same time
jobs: dict[str, dict] = {}       # kept in memory until the API stops
KEEP_JOBS = 50


def web(path: str) -> str:
    """The address of a picture on this API. The old website uses another folder name."""
    return path.replace("app/static/generated", "/api/pictures")


def analyse(request: AnalysisRequest, on_step) -> dict:
    """Download both images, find the changes and make the map pictures."""
    area = request.area.model_dump()
    on_step("Getting the satellite images")
    images = imagery.download_pair(area, (request.before.start, request.before.end),
                                   (request.after.start, request.after.end),
                                   settings.PROCESSED_DIR, imagery.OPEN_ARCHIVE)
    on_step("Getting the farmland map")
    farmland = imagery.get_farmland(area, images["before_path"].parent)
    result = run_pipeline(images["before_path"], images["after_path"], farmland, on_progress=on_step)
    numbers = result["analysis"]
    if numbers is None:
        raise PipelineError("The changes were found, but their size could not be calculated.")
    on_step("Drawing the map")
    prepared = result["prepared"]
    pictures = area_pictures(prepared["before_path"], prepared["after_path"], result["changes"]["change_map_path"])
    return {
        "changes": [{"id": number, "name": settings.CLASSES[number], "color": settings.CLASS_COLORS[number],
                     "area_ha": numbers["area_ha"][number], "percent": numbers["percent"][number]}
                    for number in settings.CHANGE_CLASS_IDS],
        "total_ha": numbers["total_changed_ha"],
        "bounds": pictures["bounds"],
        "photos": {name: web(path) for name, path in pictures["views"].get("natural", {}).items()},
        "fills": {number: web(path) for number, path in pictures["fill"].items()},
        "images_used": {"before": images["details"].get("before_images", []),
                        "after": images["details"].get("after_images", [])},
        "warnings": result["warnings"],
        "limitations": settings.LIMITATIONS,
    }


def work(job: dict, request: AnalysisRequest) -> None:
    try:
        result = analyse(request, lambda step: job.update(step=step))
        job.update(status="done", result=result)
    except (imagery.ImageryError, PipelineError) as error:
        job.update(status="failed", error=str(error))
    except Exception:
        logging.exception("An analysis stopped")
        job.update(status="failed", error="Something went wrong during the analysis. Please try again.")


@router.get("/periods")
def suggested_periods():
    before, after = imagery.latest_periods(date.today())
    return {"first": FIRST_IMAGE,
            "before": {"start": before[0], "end": before[1]}, "after": {"start": after[0], "end": after[1]}}


@router.post("", status_code=202)
def start_analysis(request: AnalysisRequest):
    problem = imagery.area_problem(imagery.area_details(request.area.model_dump()))
    if problem:
        raise HTTPException(422, problem)
    while len(jobs) >= KEEP_JOBS:
        jobs.pop(next(iter(jobs)))  # forget the oldest one
    number = uuid4().hex
    jobs[number] = {"status": "running", "step": "Waiting to start", "error": None, "result": None}
    workers.submit(work, jobs[number], request)
    return {"id": number}


@router.get("/{number}")
def read_analysis(number: str):
    if number not in jobs:
        raise HTTPException(404, "This analysis is no longer available. Please run it again.")
    return jobs[number]