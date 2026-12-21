"""API for the Positions Radar board.

    uvicorn server:app --reload --port 8000

Endpoints
    GET    /api/jobs                 board jobs (jobs you applied to are left out)
    POST   /api/scrape               run the scraper now (in the background)
    GET    /api/scrape/status        is a run going on, and how did the last one end
    GET    /api/terms                saved search terms
    PUT    /api/terms                replace the saved search terms
    GET    /api/applied              jobs you applied to
    POST   /api/applied              {"job_id": ...} -> move a job to the applied tab
    PATCH  /api/applied/{job_id}     {"status": ..., "notes": ...}
    DELETE /api/applied/{job_id}     move a job back to the board
"""

import threading
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
import scraper
import storage

STATUSES = ["Applied", "Interviewing", "Offer", "Rejected", "Withdrawn"]

app = FastAPI(title="Positions Radar")
_mutate = threading.Lock()  # serialises read-modify-write of the JSON files


# --------------------------------------------------------------------------- #
# Scraper runs
# --------------------------------------------------------------------------- #

_run = {"running": False, "started_at": None, "finished_at": None, "error": None, "demo": False}
_run_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _do_scrape(demo: bool) -> None:
    error = None
    try:
        scraper.refresh(demo=demo)
    except Exception as exc:
        error = str(exc)
    with _run_lock:
        _run.update(running=False, finished_at=_now(), error=error)


class ScrapeRequest(BaseModel):
    demo: bool = False


@app.post("/api/scrape", status_code=202)
def start_scrape(req: ScrapeRequest | None = None):
    demo = bool(req and req.demo)
    with _run_lock:
        if _run["running"]:
            return dict(_run)
        _run.update(running=True, started_at=_now(), finished_at=None, error=None, demo=demo)
    threading.Thread(target=_do_scrape, args=(demo,), daemon=True).start()
    return dict(_run)


@app.get("/api/scrape/status")
def scrape_status():
    with _run_lock:
        return dict(_run)


# --------------------------------------------------------------------------- #
# Search terms
# --------------------------------------------------------------------------- #

class Terms(BaseModel):
    terms: list[str] = Field(max_length=50)


@app.get("/api/terms")
def get_terms():
    return {"terms": storage.load_terms(), "defaults": config.DEFAULT_TERMS}


@app.put("/api/terms")
def put_terms(body: Terms):
    terms, seen = [], set()
    for t in body.terms:
        t = " ".join(t.split())[:80]
        key = scraper.normalize(t)
        if key and key not in seen:
            seen.add(key)
            terms.append(t)
    if not terms:
        raise HTTPException(400, "Keep at least one search term.")
    storage.save_terms(terms)
    return {"terms": terms, "defaults": config.DEFAULT_TERMS}


# --------------------------------------------------------------------------- #
# Jobs and the applied tracker
# --------------------------------------------------------------------------- #

@app.get("/api/jobs")
def get_jobs():
    payload = storage.load_jobs()
    applied_ids = {a["id"] for a in storage.load_applied()}
    terms = storage.load_terms()
    jobs = []
    for job in payload.get("jobs", []):
        if job["id"] in applied_ids:
            continue
        # Re-check against the current terms, so a removed term hides its jobs at once.
        matched = scraper.match_title(job["title"], terms)
        if matched:
            jobs.append({**job, "matched": matched})
    return {**payload, "jobs": jobs, "terms": terms}


class ApplyRequest(BaseModel):
    job_id: str


class AppliedUpdate(BaseModel):
    status: str | None = None
    notes: str | None = Field(default=None, max_length=2000)


@app.get("/api/applied")
def get_applied():
    items = storage.load_applied()
    return {"applied": sorted(items, key=lambda a: a["applied_at"], reverse=True), "statuses": STATUSES}


@app.post("/api/applied", status_code=201)
def mark_applied(req: ApplyRequest):
    with _mutate:
        items = storage.load_applied()
        existing = next((a for a in items if a["id"] == req.job_id), None)
        if existing:
            return existing
        job = next((j for j in storage.load_jobs().get("jobs", []) if j["id"] == req.job_id), None)
        if not job:
            raise HTTPException(404, "Job not found on the board.")
        entry = {**job, "applied_at": _now(), "status": "Applied", "notes": ""}
        items.append(entry)
        storage.save_applied(items)
        return entry


@app.patch("/api/applied/{job_id}")
def update_applied(job_id: str, body: AppliedUpdate):
    if body.status is not None and body.status not in STATUSES:
        raise HTTPException(400, f"Status must be one of {STATUSES}.")
    with _mutate:
        items = storage.load_applied()
        entry = next((a for a in items if a["id"] == job_id), None)
        if not entry:
            raise HTTPException(404, "Not in your applied list.")
        if body.status is not None:
            entry["status"] = body.status
        if body.notes is not None:
            entry["notes"] = body.notes
        storage.save_applied(items)
        return entry


@app.delete("/api/applied/{job_id}", status_code=204)
def unapply(job_id: str):
    with _mutate:
        items = storage.load_applied()
        storage.save_applied([a for a in items if a["id"] != job_id])


# --------------------------------------------------------------------------- #
# Serve the built React app (after `npm run build` in frontend/)
# --------------------------------------------------------------------------- #

if config.FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(config.FRONTEND_DIST / "index.html")
