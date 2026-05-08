"""
Review dashboard server for the Quran video pipeline.

Serves a local web UI for reviewing, editing, and approving queued videos
before they are scheduled for posting.

Run with:
    uvicorn server:app --port 3000 --reload
or:
    python server.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# ── environment ──────────────────────────────────────────────────────────────
PROJECT_DIR = Path(__file__).parent
load_dotenv(PROJECT_DIR / ".env")

# ── optional imports ──────────────────────────────────────────────────────────
try:
    from schedule import schedule_video  # type: ignore
except ImportError:
    print(
        "[server] WARNING: could not import schedule_video from schedule.py — "
        "approvals will be saved but not scheduled automatically.",
        file=sys.stderr,
    )
    schedule_video = None  # type: ignore

try:
    from describe import generate_description  # type: ignore
except ImportError:
    print(
        "[server] WARNING: could not import generate_description from describe.py.",
        file=sys.stderr,
    )
    generate_description = None  # type: ignore

# ── paths ─────────────────────────────────────────────────────────────────────
PROCESSED_DIR = PROJECT_DIR / "videos" / "processed"
FINISHED_DIR = Path("/Users/randyschutt/projects/1. Quran readings/Finished Editing")
STATIC_DIR = PROJECT_DIR / "static"

QUEUE_FILE = PROJECT_DIR / "queue.json"
APPROVED_FILE = PROJECT_DIR / "approved.json"
SKIPPED_FILE = PROJECT_DIR / "skipped.json"

VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}

# ── helpers ───────────────────────────────────────────────────────────────────

def _load_json(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            pass
    return default


def _save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, default=str))


def _load_queue() -> list[dict]:
    return _load_json(QUEUE_FILE, [])


def _save_queue(queue: list[dict]) -> None:
    _save_json(QUEUE_FILE, queue)


def _load_approved() -> list[dict]:
    return _load_json(APPROVED_FILE, [])


def _save_approved(approved: list[dict]) -> None:
    _save_json(APPROVED_FILE, approved)


def _load_skipped() -> list[dict]:
    return _load_json(SKIPPED_FILE, [])


def _save_skipped(skipped: list[dict]) -> None:
    _save_json(SKIPPED_FILE, skipped)


def _video_url(filename: str) -> str:
    """Return the URL path that serves the given filename."""
    # Check processed dir first, then finished dir
    if (PROCESSED_DIR / filename).exists():
        return f"/videos/processed/{filename}"
    return f"/videos/finished/{filename}"


# ── FastAPI app ───────────────────────────────────────────────────────────────
app = FastAPI(title="Quran Pipeline Review Dashboard")

# Mount video directories as static file trees
if PROCESSED_DIR.exists():
    app.mount("/videos/processed", StaticFiles(directory=str(PROCESSED_DIR)), name="processed")

if FINISHED_DIR.exists():
    app.mount(
        "/videos/finished",
        StaticFiles(directory=str(FINISHED_DIR)),
        name="finished",
    )

# Mount everything under /static EXCEPT index.html (served by root route)
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static_assets")


# ── routes ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return HTMLResponse(content=index_path.read_text(), status_code=200)


@app.get("/api/queue")
async def get_queue():
    """Return list of pending (not approved, not skipped) queue items."""
    queue = _load_queue()
    approved_ids = {item["id"] for item in _load_approved()}
    skipped_ids = {item["id"] for item in _load_skipped()}

    pending = [
        item for item in queue
        if item["id"] not in approved_ids and item["id"] not in skipped_ids
    ]

    # Enrich each item with a video_url if missing
    for item in pending:
        if "video_url" not in item or not item["video_url"]:
            item["video_url"] = _video_url(item.get("filename", ""))

    return {"items": pending, "count": len(pending)}


class ApproveRequest(BaseModel):
    id: str
    full_text: str


@app.post("/api/approve")
async def approve(req: ApproveRequest):
    """Approve a video: save to approved.json and optionally schedule it."""
    queue = _load_queue()
    item = next((i for i in queue if i["id"] == req.id), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Item {req.id!r} not found in queue")

    # Persist the edited text back onto the item
    item["full_text"] = req.full_text

    approved = _load_approved()
    # Avoid duplicates
    approved = [a for a in approved if a["id"] != req.id]
    approved.append(item)
    _save_approved(approved)

    # Attempt to schedule
    schedule_result = None
    if schedule_video is not None:
        try:
            schedule_result = schedule_video(item)
        except Exception as exc:
            print(f"[server] schedule_video() raised: {exc}", file=sys.stderr)
            schedule_result = {"error": str(exc)}

    return {
        "ok": True,
        "id": req.id,
        "scheduled": schedule_result,
    }


class SkipRequest(BaseModel):
    id: str


@app.post("/api/skip")
async def skip(req: SkipRequest):
    """Move an item to the end of the queue (persisted in skipped.json)."""
    queue = _load_queue()
    item = next((i for i in queue if i["id"] == req.id), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Item {req.id!r} not found in queue")

    skipped = _load_skipped()
    skipped = [s for s in skipped if s["id"] != req.id]
    skipped.append(item)
    _save_skipped(skipped)

    return {"ok": True, "id": req.id}


@app.get("/api/stats")
async def stats():
    """Return counts of pending, approved, and skipped items."""
    queue = _load_queue()
    approved = _load_approved()
    skipped = _load_skipped()

    approved_ids = {item["id"] for item in approved}
    skipped_ids = {item["id"] for item in skipped}

    pending_count = sum(
        1 for item in queue
        if item["id"] not in approved_ids and item["id"] not in skipped_ids
    )

    return {
        "pending": pending_count,
        "approved": len(approved),
        "skipped": len(skipped),
        "scheduled": len(approved),  # treat approved ≈ scheduled for now
    }


# ── dev entrypoint ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=3000, reload=True)
