"""Runs long work in the background, so the website never has to wait for one long answer."""
import logging
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response

from backend.app.models import FIRST_IMAGE, AnalysisRequest, HistoryRequest
from config import settings
from modules.integration import imagery
from modules.integration.pipeline import PipelineError, run_pipeline
from modules.reporting.report_generator import create_report
from modules.visualization.images import area_pictures

router = APIRouter(prefix="/api")
workers = ThreadPoolExecutor(int(os.environ.get("TERRASCOPE_WORKERS", 2)))  # long tasks at the same time
jobs: dict[str, dict] = {}       # kept in memory until the API stops
reports: dict[str, tuple] = {}   # what the PDF report of an analysis needs
KEEP_JOBS = 50
MAX_OPEN_JOBS = 5
KEEP_FOLDERS = int(os.environ.get("TERRASCOPE_KEEP_FOLDERS", 0))  # 0 keeps everything, as on our own computers


def web(path: str) -> str:
    """The address of a picture on this API. The old website uses another folder name."""
    return path.replace("app/static/generated", "/api/pictures")


def remove_old_folders() -> None:
    """An online server has little space, so it keeps only the newest image folders."""
    if not KEEP_FOLDERS:
        return
    folders = [folder for folder in settings.PROCESSED_DIR.iterdir() if folder.is_dir()]
    for folder in sorted(folders, key=lambda item: item.stat().st_mtime, reverse=True)[KEEP_FOLDERS:]:
        shutil.rmtree(folder, ignore_errors=True)


def report_context(request: AnalysisRequest, details: dict) -> dict:
    """The facts about this analysis that are printed in the PDF report."""
    west, south, east, north = imagery.area_details(request.area.model_dump())["bbox"]
    label = lambda period: f"{period.start:%d %b %Y} to {period.end:%d %b %Y}"
    return {"area_name": f"Area near {(south + north) / 2:.4f}, {(west + east) / 2:.4f}",
            "source": f"Sentinel-2 L2A, {imagery.OPEN_ARCHIVE}",
            "before_label": label(request.before), "after_label": label(request.after),
            "years": (request.after.start - request.before.start).days / 365.25,
            "metadata": {"Download": details}, "is_practice": False,
            "starts": (request.before.start, request.after.start)}


def analyse(number: str, request: AnalysisRequest, on_step) -> dict:
    """Download both images, find the changes and make the map pictures."""
    remove_old_folders()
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
    reports[number] = result, report_context(request, images["details"])
    return {
        "id": number,
        "before": request.before.model_dump(mode="json"),
        "after": request.after.model_dump(mode="json"),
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


def measure_months(number: str, request: HistoryRequest, on_step) -> dict:
    """The size of plants, water and other land in every month since 2019."""
    on_step("Looking for all satellite images since 2019")
    found = imagery.get_history(request.area.model_dump(), settings.PROCESSED_DIR,
                                lambda done, total: on_step(f"Measuring month {done} of {total}"))
    kinds = ("vegetation_ha", "water_ha", "built_bare_ha")
    return {"source": found["source"],
            "months": [{"month": row["month"], **{kind: row[kind] for kind in kinds}} for row in found["rows"]]}


def work(task, number: str, request) -> None:
    job = jobs[number]
    try:
        result = task(number, request, lambda step: job.update(step=step))
        job.update(status="done", result=result)
    except (imagery.ImageryError, PipelineError) as error:
        job.update(status="failed", error=str(error))
    except Exception:
        logging.exception("A long task stopped")
        job.update(status="failed", error="Something went wrong. Please try again.")


def start(task, request) -> dict:
    problem = imagery.area_problem(imagery.area_details(request.area.model_dump()))
    if problem:
        raise HTTPException(422, problem)
    if sum(job["status"] == "running" for job in jobs.values()) >= MAX_OPEN_JOBS:
        raise HTTPException(429, "The server is busy with other analyses. Please try again in a few minutes.")
    while len(jobs) >= KEEP_JOBS:  # forget the oldest one
        oldest = next(iter(jobs))
        jobs.pop(oldest)
        reports.pop(oldest, None)
    number = uuid4().hex
    jobs[number] = {"status": "running", "step": "Waiting to start", "error": None, "result": None}
    workers.submit(work, task, number, request)
    return {"id": number}


@router.get("/periods")
def suggested_periods():
    before, after = imagery.latest_periods(date.today())
    return {"first": FIRST_IMAGE,
            "before": {"start": before[0], "end": before[1]}, "after": {"start": after[0], "end": after[1]}}


@router.post("/analyses", status_code=202)
def start_analysis(request: AnalysisRequest):
    return start(analyse, request)


@router.post("/histories", status_code=202)
def start_history(request: HistoryRequest):
    return start(measure_months, request)


@router.get("/jobs/{number}")
def read_job(number: str):
    if number not in jobs:
        raise HTTPException(404, "This result is no longer available. Please run it again.")
    return jobs[number]


@router.get("/analyses/{number}/report")
def download_report(number: str):
    if number not in reports or not Path(reports[number][0]["changes"]["change_map_path"]).exists():
        raise HTTPException(404, "This result is no longer available. Please run it again.")
    return Response(create_report(*reports[number]), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="terrascope_report.pdf"'})
