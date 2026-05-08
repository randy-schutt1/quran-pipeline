import json
import os
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import surahs as surahs_mod
import tracker as tracker_mod

TRANSCRIPTS_DIR = Path(__file__).parent / "transcripts"


def _build_transcript_text(transcript_path: Path) -> str:
    data = json.loads(transcript_path.read_text())
    words = [w["text"] for w in data.get("words", []) if w.get("type") == "word"]
    return " ".join(words)


def _call_claude(prompt: str) -> str:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        messages=[{"role": "user", "content": prompt}],
    )
    for block in response.content:
        if block.type == "text":
            return block.text.strip()
    return ""


def generate_description(video_path: str | Path) -> dict:
    video_path = Path(video_path)
    parsed = surahs_mod.parse_filename(video_path.name)

    surah_num = parsed["surah"]
    surah_name = parsed["name"]
    part = parsed["part"]
    part_label = parsed["part_label"]

    row = tracker_mod.find_row(surah_num, part) if surah_num else None
    tracker_title = (row.get("Title") or "") if row else ""

    transcript_path = TRANSCRIPTS_DIR / (video_path.stem + ".json")

    if transcript_path.exists():
        transcript_text = _build_transcript_text(transcript_path)
        prompt = (
            f"You are writing a social media description for a Quran recitation video.\n\n"
            f"Surah {surah_num}: {surah_name} — {part_label}"
            + (f" | {tracker_title}" if tracker_title else "")
            + f"\n\nTranscript excerpt:\n{transcript_text[:4000]}\n\n"
            "Write 1-2 sentences that capture the essence and spiritual significance of what was "
            "recited. Be reflective and sincere. Do not include hashtags or labels like 'Description:'."
        )
    else:
        prompt = (
            f"You are writing a social media description for a Quran recitation video.\n\n"
            f"Surah {surah_num}: {surah_name} — {part_label}"
            + (f" | {tracker_title}" if tracker_title else "")
            + "\n\nNo transcript is available. Write 1-2 sentences about the spiritual themes and "
            "significance of this surah for the given portion. Be reflective and sincere. "
            "Do not include hashtags or labels like 'Description:'."
        )

    excerpt = _call_claude(prompt)

    name_no_spaces = surah_name.replace(" ", "").replace("'", "").replace("-", "")
    hashtags = (
        f"#Quran #ClearQuran #{name_no_spaces} #Surah{surah_num} "
        "#QuranRecitation #IslamicContent #DailyQuran"
    )

    header = f"Surah {surah_num}: {surah_name} — {part_label}"
    if tracker_title:
        header += f" | {tracker_title}"

    full_text = f"{header}\n\n{excerpt}\n\n{hashtags}"

    title = header
    return {
        "title": title,
        "description": excerpt,
        "hashtags": hashtags,
        "full_text": full_text,
    }


def main():
    if len(sys.argv) < 2:
        print("Usage: python describe.py <video_path>", file=sys.stderr)
        sys.exit(1)

    result = generate_description(sys.argv[1])
    print(result["full_text"])


if __name__ == "__main__":
    main()
