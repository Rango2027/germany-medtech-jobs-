from datetime import date, timedelta
from typing import Dict


def _is_true(value: str) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "completed")


def get_search_since(meta: Dict[str, str], today: date, initial_start_date: str, overlap_days: int = 2) -> str:
    """Use the fixed initial backfill once, then resume with a small overlap.

    Older META rows may contain a recent legacy resume date. They must not
    silently skip the requested initial history before the backfill marker exists.
    """
    initial = date.fromisoformat(initial_start_date)
    if not _is_true(meta.get("initial_backfill_completed", "")):
        return initial.isoformat()
    try:
        saved = date.fromisoformat((meta.get("resume_since_date") or initial.isoformat())[:10])
    except (TypeError, ValueError):
        return initial.isoformat()
    saved = min(saved, today)
    return max(initial, saved - timedelta(days=max(0, overlap_days))).isoformat()


def build_checkpoint_updates(meta: Dict[str, str], today: date, search_complete: bool) -> Dict[str, str]:
    """Advance only after every search query completed successfully."""
    if search_complete:
        return {"initial_backfill_completed": "true", "resume_since_date": today.isoformat()}
    if not _is_true(meta.get("initial_backfill_completed", "")):
        return {"initial_backfill_completed": "false"}
    return {}
