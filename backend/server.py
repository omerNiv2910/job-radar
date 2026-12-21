"""API for the Positions Radar board.

    uvicorn server:app --reload --port 8000

Endpoints
    GET    /healthz                  health check for the host (no password)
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

import base64
import secrets
import threading
import time
import traceback
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config
import scraper
import storage

STATUSES = ["Applied", "Interviewing", "Offer", "Rejected", "Withdrawn"]

@asynccontextmanager
async def lifespan(app):
    if config.AUTO_SCRAPE_HOURS > 0:
        threading.Thread(target=_auto_scrape_loop, daemon=True).start()
    yield


app = FastAPI(title="Positions Radar", lifespan=lifespan)


@app.exception_handler(storage.DatabaseError)
async def database_error(request: Request, exc: storage.DatabaseError):
    # Show the real reason on the board instead of a bare "Internal Server Error".
    return JSONResponse({"detail": str(exc)}, status_code=503)
_mutate = threading.Lock()  # serialises read-modify-write of the JSON files


# --------------------------------------------------------------------------- #
# Password (HTTP Basic auth: the browser asks once and remembers it)
# --------------------------------------------------------------------------- #

def _password_ok(header: str) -> bool:
    if not header.startswith("Basic "):
        return False
    try:
        _, _, given = base64.b64decode(header[6:]).decode().partition(":")
    except Exception:
        return False
    return secrets.compare_digest(given.encode(), config.PASSWORD.encode())


@app.middleware("http")
async def require_password(request: Request, call_next):
    if config.PASSWORD and request.url.path != "/healthz" \
            and not _password_ok(request.headers.get("authorization", "")):
        return PlainTextResponse("Password needed", status_code=401,
                                 headers={"WWW-Authenticate": 'Basic realm="Positions Radar"'})
    return await call_next(request)


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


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
    except storage.DatabaseError as exc:
        error = str(exc)
        print(f"[scraper] {error}", flush=True)
    except Exception as exc:
        error = str(exc)
        traceback.print_exc()
    with _run_lock:
        _run.update(running=False, finished_at=_now(), error=error)


def _start_run(demo: bool) -> dict:
    """Start a scraper run in the background unless one is already going."""
    with _run_lock:
        if not _run["running"]:
            _run.update(running=True, started_at=_now(), finished_at=None, error=None, demo=demo)
            threading.Thread(target=_do_scrape, args=(demo,), daemon=True).start()
        return dict(_run)


def _board_age_hours() -> float:
    updated = storage.load_jobs().get("updated_at")
    if not updated:
        return float("inf")
    return (datetime.now(timezone.utc) - datetime.fromisoformat(updated)).total_seconds() / 3600


def _auto_scrape_loop() -> None:
    """Keep the board fresh: scrape whenever it is older than AUTO_SCRAPE_HOURS."""
    while True:
        try:
            if _board_age_hours() >= config.AUTO_SCRAPE_HOURS:
                _start_run(demo=False)
        except Exception:
            traceback.print_exc()  # shows in the host's logs; try again on the next check
        time.sleep(15 * 60)


class ScrapeRequest(BaseModel):
    demo: bool = False


@app.post("/api/scrape", status_code=202)
def start_scrape(req: ScrapeRequest | None = None):
    demo = bool(req and req.demo)
    if demo and not config.ALLOW_DEMO:
        raise HTTPException(403, "Demo data is turned off here.")
    return _start_run(demo)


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
    return {**payload, "jobs": jobs, "terms": terms, "demo_allowed": config.ALLOW_DEMO,
            "auto_scrape_hours": config.AUTO_SCRAPE_HOURS, "max_age_days": config.MAX_AGE_DAYS}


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
