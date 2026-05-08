"""Read and update the Quran Readings Tracker Excel spreadsheet."""

from pathlib import Path
import openpyxl

TRACKER_PATH = Path("/Users/randyschutt/projects/1. Quran readings/Quran Readings Tracker.xlsx")


def load_tracker() -> list[dict]:
    """Return all rows from the Video Tracker sheet as a list of dicts."""
    wb = openpyxl.load_workbook(TRACKER_PATH)
    ws = wb["Video Tracker"]

    headers = [cell.value for cell in ws[1]]
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(row):
            continue
        rows.append(dict(zip(headers, row)))
    return rows


def find_row(surah_num: int, part: str) -> dict | None:
    """Find a tracker row by surah number and part."""
    rows = load_tracker()
    part_str = str(part).lower()
    for row in rows:
        if row.get("#") is None:
            continue
        try:
            if int(row.get("Surah", 0)) == surah_num:
                row_part = str(row.get("Part", "")).lower().strip()
                if row_part == part_str or row_part == part_str.lstrip("0"):
                    return row
        except (ValueError, TypeError):
            continue
    return None


def update_status(surah_num: int, part: str, status: str) -> bool:
    """Update the Status column for a given surah/part. Returns True on success."""
    wb = openpyxl.load_workbook(TRACKER_PATH)
    ws = wb["Video Tracker"]

    headers = [cell.value for cell in ws[1]]
    try:
        status_col = headers.index("Status") + 1
        surah_col = headers.index("Surah") + 1
        part_col = headers.index("Part") + 1
    except ValueError:
        return False

    part_str = str(part).lower()
    for row in ws.iter_rows(min_row=2):
        row_surah = row[surah_col - 1].value
        row_part = str(row[part_col - 1].value or "").lower().strip()
        try:
            if int(row_surah or 0) == surah_num and (
                row_part == part_str or row_part == part_str.lstrip("0")
            ):
                row[status_col - 1].value = status
                wb.save(TRACKER_PATH)
                return True
        except (ValueError, TypeError):
            continue
    return False


def get_scheduled_date(surah_num: int, part: str):
    """Return the scheduled post date for a given video, or None."""
    row = find_row(surah_num, part)
    if row:
        return row.get("Scheduled Post Date")
    return None


def get_all_pending() -> list[dict]:
    """Return all rows where Status is 'Edited' (ready to review and schedule)."""
    return [r for r in load_tracker() if str(r.get("Status", "")).lower() == "edited"]
