"""Populate queue.json from edited videos + generate descriptions.

Run this to build the review queue:
    python populate_queue.py              # all Edited videos
    python populate_queue.py --finished   # only Finished Editing/ folder
    python populate_queue.py --raw        # only processed/ folder
"""

import json
import sys
import uuid
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from surahs import parse_filename
from tracker import get_all_pending, load_tracker
from describe import generate_description

QUEUE_FILE = Path(__file__).parent / "queue.json"
FINISHED_DIR = Path("/Users/randyschutt/projects/1. Quran readings/Finished Editing")
PROCESSED_DIR = Path(__file__).parent / "videos/processed"


def build_queue_item(video_path: Path, tracker_row: dict | None = None) -> dict:
    parsed = parse_filename(video_path.name)
    print(f"  Generating description for {video_path.name}...", end=" ", flush=True)
    try:
        desc = generate_description(video_path)
    except Exception as e:
        print(f"FAILED ({e})")
        desc = {
            "title": parsed.get("raw", video_path.stem),
            "description": "",
            "hashtags": "#Quran #QuranRecitation",
            "full_text": f"Surah {parsed.get('surah')} — {parsed.get('name')}\n\n#Quran #QuranRecitation",
        }
    else:
        print("OK")

    scheduled_date = None
    if tracker_row:
        scheduled_date = tracker_row.get("Scheduled Post Date")
        if scheduled_date:
            scheduled_date = str(scheduled_date)

    # video_url is served by the FastAPI server
    if video_path.parent.name == "Finished Editing":
        video_url = f"/videos/finished/{video_path.name}"
    else:
        video_url = f"/videos/processed/{video_path.name}"

    return {
        "id": str(uuid.uuid4()),
        "filename": video_path.name,
        "video_url": video_url,
        "title": desc["title"],
        "description": desc["description"],
        "hashtags": desc["hashtags"],
        "full_text": desc["full_text"],
        "scheduled_date": scheduled_date,
        "surah": parsed.get("surah"),
        "part": parsed.get("part"),
    }


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else None

    # Load existing queue to avoid re-generating descriptions
    existing = {}
    if QUEUE_FILE.exists():
        for item in json.loads(QUEUE_FILE.read_text()):
            existing[item["filename"]] = item

    tracker_rows = {
        f"{r.get('Output Filename', '')}": r
        for r in load_tracker()
        if r.get("Output Filename")
    }

    queue = []

    if mode != "--raw":
        print(f"\nScanning Finished Editing/ ({FINISHED_DIR})...")
        for video in sorted(FINISHED_DIR.glob("*.mp4")):
            if video.name in existing:
                print(f"  Skipping {video.name} (already in queue)")
                queue.append(existing[video.name])
                continue
            row = tracker_rows.get(video.name)
            queue.append(build_queue_item(video, row))

    if mode != "--finished":
        print(f"\nScanning processed/ ({PROCESSED_DIR})...")
        for video in sorted(PROCESSED_DIR.glob("*.mp4")):
            if video.name in existing:
                print(f"  Skipping {video.name} (already in queue)")
                queue.append(existing[video.name])
                continue
            row = tracker_rows.get(video.name)
            queue.append(build_queue_item(video, row))

    QUEUE_FILE.write_text(json.dumps(queue, indent=2, default=str))
    print(f"\nQueue saved to {QUEUE_FILE} ({len(queue)} items)")


if __name__ == "__main__":
    main()
