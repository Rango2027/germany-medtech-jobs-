from datetime import date

from src.checkpoint import get_search_since, build_checkpoint_updates


def test_first_optimized_run_uses_mid_november_even_with_legacy_meta_date():
    meta = {"resume_since_date": "2026-12-25", "last_run_tehran": "2026-12-26 01:09:49"}
    assert get_search_since(meta, date(2026, 12, 26), "2026-11-16") == "2026-11-16"


def test_incremental_run_uses_two_day_overlap_after_backfill():
    meta = {"initial_backfill_completed": "true", "resume_since_date": "2026-12-26"}
    assert get_search_since(meta, date(2026, 12, 27), "2026-11-16") == "2026-12-24"


def test_checkpoint_advances_only_after_successful_full_search():
    meta = {"initial_backfill_completed": "false", "resume_since_date": "2026-12-25"}
    assert build_checkpoint_updates(meta, date(2026, 12, 26), True) == {
        "initial_backfill_completed": "true", "resume_since_date": "2026-12-26"
    }
    assert build_checkpoint_updates(meta, date(2026, 12, 26), False) == {
        "initial_backfill_completed": "false"
    }


def test_corrupt_checkpoint_falls_back_to_initial_start():
    meta = {"initial_backfill_completed": "true", "resume_since_date": "not-a-date"}
    assert get_search_since(meta, date(2026, 12, 27), "2026-11-16") == "2026-11-16"
