"""Process a raw video through the full editing pipeline.

Usage:
    python pipeline.py "path/to/Surah 33 pt 1.mov"
    python pipeline.py --batch "path/to/raw/folder"
"""

import os
import sys
import shutil
import subprocess
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

VIDEO_STUDIO = Path("/Users/randyschutt/projects/video-studio")
VENV_PYTHON = VIDEO_STUDIO / "venv/bin/python"
TRANSCRIBE_SCRIPT = VIDEO_STUDIO / "video-use/helpers/transcribe.py"
RENDER_SCRIPT = VIDEO_STUDIO / "video-use/helpers/render.py"
BURN_FINISH = VIDEO_STUDIO / "burn_finish.py"

PROCESSED_DIR = Path(__file__).parent / "videos/processed"
FAILED_DIR = Path(__file__).parent / "videos/failed"
TRANSCRIPTS_DIR = Path(__file__).parent / "transcripts"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
FAILED_DIR.mkdir(parents=True, exist_ok=True)
TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)


def python_cmd() -> str:
    """Use the video-studio venv Python if available, else system Python."""
    if VENV_PYTHON.exists():
        return str(VENV_PYTHON)
    return sys.executable


def transcribe(video_path: Path) -> Path | None:
    """Run ElevenLabs transcription. Returns path to transcript JSON or None on failure."""
    transcript_out = TRANSCRIPTS_DIR / f"{video_path.stem}.json"
    if transcript_out.exists():
        print(f"  Transcript already exists: {transcript_out.name}")
        return transcript_out

    print(f"  Transcribing {video_path.name}...")
    result = subprocess.run(
        [python_cmd(), str(TRANSCRIBE_SCRIPT), str(video_path), "--edit-dir", str(TRANSCRIPTS_DIR)],
        capture_output=True,
        text=True,
        env={**os.environ, "ELEVENLABS_API_KEY": os.getenv("ELEVENLABS_API_KEY", "")},
    )
    if result.returncode != 0:
        print(f"  ERROR: Transcription failed:\n{result.stderr}")
        return None

    # transcribe.py writes to <edit_dir>/transcripts/<stem>.json
    expected = TRANSCRIPTS_DIR / "transcripts" / f"{video_path.stem}.json"
    if expected.exists():
        shutil.move(str(expected), str(transcript_out))
    elif not transcript_out.exists():
        print(f"  WARNING: Transcript not found at expected path {transcript_out}")
        return None

    return transcript_out


def run_burn_finish(video_path: Path, output_path: Path) -> bool:
    """Run burn_finish.py to add title card, burn subtitles, normalize audio."""
    print(f"  Running burn_finish.py...")
    result = subprocess.run(
        [python_cmd(), str(BURN_FINISH)],
        capture_output=True,
        text=True,
        cwd=str(VIDEO_STUDIO),
        env={
            **os.environ,
            "INPUT_VIDEO": str(video_path),
            "OUTPUT_VIDEO": str(output_path),
            "ELEVENLABS_API_KEY": os.getenv("ELEVENLABS_API_KEY", ""),
        },
    )
    if result.returncode != 0:
        print(f"  ERROR: burn_finish.py failed:\n{result.stderr}")
        return False
    return True


def process_video(video_path: Path) -> Path | None:
    """Run the full pipeline on a raw video. Returns path to processed video or None."""
    video_path = Path(video_path).resolve()
    output_name = video_path.stem + ".mp4"
    output_path = PROCESSED_DIR / output_name

    if output_path.exists():
        print(f"Already processed: {output_name}")
        return output_path

    print(f"\nProcessing: {video_path.name}")

    # Step 1: Transcribe
    transcript = transcribe(video_path)
    if transcript is None:
        _mark_failed(video_path, "Transcription failed")
        return None

    # Step 2: Render (title card + captions + audio) via burn_finish.py
    success = run_burn_finish(video_path, output_path)
    if not success or not output_path.exists():
        _mark_failed(video_path, "Render failed")
        return None

    print(f"  Done → {output_path}")
    return output_path


def _mark_failed(video_path: Path, reason: str):
    note_path = FAILED_DIR / f"{video_path.stem}.txt"
    note_path.write_text(f"File: {video_path}\nReason: {reason}\n")
    print(f"  Marked as failed: {note_path.name}")


def batch_process(folder: Path):
    """Process all .mov/.mp4 files in a folder."""
    videos = sorted(list(folder.glob("*.mov")) + list(folder.glob("*.MOV")) + list(folder.glob("*.mp4")))
    print(f"Found {len(videos)} videos in {folder}")
    success, failed = 0, 0
    for v in videos:
        result = process_video(v)
        if result:
            success += 1
        else:
            failed += 1
    print(f"\nComplete: {success} processed, {failed} failed")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)

    if args[0] == "--batch":
        folder = Path(args[1]) if len(args) > 1 else Path(__file__).parent / "videos/raw"
        batch_process(folder)
    else:
        result = process_video(Path(args[0]))
        if not result:
            sys.exit(1)
