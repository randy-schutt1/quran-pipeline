"""Buffer API integration — uploads approved videos and schedules them."""

import os
import json
import requests
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

BUFFER_TOKEN = os.getenv("BUFFER_ACCESS_TOKEN", "")
BUFFER_API = "https://api.bufferapp.com/1"

# Set these to your Buffer profile IDs (get them from /api/profiles endpoint)
# Run: python schedule.py --list-profiles  to find your profile IDs
PROFILE_IDS: list[str] = []


def get_profiles() -> list[dict]:
    """List all connected Buffer profiles."""
    resp = requests.get(
        f"{BUFFER_API}/profiles.json",
        params={"access_token": BUFFER_TOKEN},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def upload_media(video_path: Path) -> str:
    """Upload a video file to Buffer and return the media ID."""
    with open(video_path, "rb") as f:
        resp = requests.post(
            f"{BUFFER_API}/media/upload.json",
            data={"access_token": BUFFER_TOKEN},
            files={"file": (video_path.name, f, "video/mp4")},
            timeout=120,
        )
    resp.raise_for_status()
    return resp.json()["id"]


def schedule_video(item: dict) -> dict:
    """Schedule an approved video to all configured Buffer profiles.

    item keys: filename, full_text, scheduled_date, video_url (local path)
    Returns dict with status and any errors per profile.
    """
    if not BUFFER_TOKEN:
        raise RuntimeError("BUFFER_ACCESS_TOKEN not set in .env")
    if not PROFILE_IDS:
        raise RuntimeError(
            "PROFILE_IDS not configured in schedule.py — run `python schedule.py --list-profiles` first"
        )

    # Resolve local video path
    video_path = _resolve_video_path(item)
    if not video_path or not video_path.exists():
        raise FileNotFoundError(f"Video file not found for: {item.get('filename')}")

    # Parse scheduled date from tracker (may be a datetime object or string)
    scheduled_at = _parse_scheduled_date(item.get("scheduled_date"))

    # Upload video to Buffer
    media_id = upload_media(video_path)

    results = {}
    for profile_id in PROFILE_IDS:
        payload = {
            "access_token": BUFFER_TOKEN,
            "profile_ids[]": profile_id,
            "text": item.get("full_text", ""),
            "media[video]": media_id,
            "scheduled_at": scheduled_at,
        }
        resp = requests.post(
            f"{BUFFER_API}/updates/create.json",
            data=payload,
            timeout=60,
        )
        try:
            resp.raise_for_status()
            results[profile_id] = {"status": "scheduled", "id": resp.json().get("updates", [{}])[0].get("id")}
        except requests.HTTPError as e:
            results[profile_id] = {"status": "error", "error": str(e), "body": resp.text}

    return results


def _resolve_video_path(item: dict) -> Path | None:
    filename = item.get("filename", "")
    processed = Path("/Users/randyschutt/projects/quran-pipeline/videos/processed") / filename
    if processed.exists():
        return processed
    finished = Path("/Users/randyschutt/projects/1. Quran readings/Finished Editing") / filename
    if finished.exists():
        return finished
    return None


def _parse_scheduled_date(date_val) -> str:
    """Convert date value to ISO 8601 string for Buffer API."""
    if isinstance(date_val, datetime):
        if date_val.tzinfo is None:
            date_val = date_val.replace(tzinfo=timezone.utc)
        return date_val.isoformat()
    if isinstance(date_val, str) and date_val:
        return date_val
    # Default to now if no date set
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    import sys
    if "--list-profiles" in sys.argv:
        profiles = get_profiles()
        print("\nYour Buffer profiles:")
        for p in profiles:
            print(f"  {p['id']}  {p['service']}  {p.get('service_username', '')}")
        print(f"\nAdd the IDs you want to PROFILE_IDS in schedule.py")
    else:
        print("Usage: python schedule.py --list-profiles")
