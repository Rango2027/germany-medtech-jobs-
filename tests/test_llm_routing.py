from src.config import OPENROUTER_FREE_MODELS, OPENROUTER_MAX_INPUT_CHARS, OPENROUTER_MAX_OUTPUT_TOKENS, OPENROUTER_MAX_REQUESTS_PER_DAY
from src.llm_extractor import _json_object, _match_score, _source_type, RUN_STATS, set_request_limit

def test_three_free_models_are_prioritized_in_order():
    assert OPENROUTER_FREE_MODELS == [
        "google/gemma-4-26b-a4b-it:free",
        "nvidia/nemotron-3.5-lightning:free",
        "openrouter/free",
    ]

def test_llm_budget_preserves_enough_room_for_evidence_and_json():
    assert OPENROUTER_MAX_INPUT_CHARS == 3600
    assert OPENROUTER_MAX_OUTPUT_TOKENS == 600
    assert OPENROUTER_MAX_REQUESTS_PER_DAY == 40

def test_json_parser_handles_fenced_json():
    assert _json_object("```json\n{\"is_job_posting\": true}\n```") == {"is_job_posting": True}

def test_medtech_match_score_rewards_relevant_duties():
    score = _match_score({"job_title": "Dental Field Service Engineer", "required_skills": "CBCT repair and maintenance", "job_family": "Service", "category": "DENTAL"})
    assert score >= 70

def test_source_type_detects_aggregators():
    assert _source_type("https://www.linkedin.com/jobs/view/123") == "Aggregator"


def test_sheet_audit_columns_are_appended():
    from src.config import BASE_HEADERS, ADDED_HEADERS, HEADERS
    assert HEADERS[:len(BASE_HEADERS)] == BASE_HEADERS
    assert ADDED_HEADERS[-2:] == ["Verification Status", "LLM Model"]


def test_daily_request_budget_can_be_reduced_for_remaining_quota():
    set_request_limit(7)
    assert RUN_STATS["request_limit"] == 7
    set_request_limit(45)


def test_unavailable_models_are_not_retried_for_every_candidate(monkeypatch):
    import src.llm_extractor as extractor

    extractor.reset_run_stats()
    monkeypatch.setattr(extractor, "OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(extractor, "OPENROUTER_FREE_MODELS", ["bad-404", "bad-400", "limited-429"])
    calls = []

    class Response:
        def __init__(self, status_code):
            self.status_code = status_code

    def fake_post(url, headers=None, json=None, timeout=None):
        model = json["model"]
        calls.append(model)
        return Response({"bad-404": 404, "bad-400": 400, "limited-429": 429}[model])

    monkeypatch.setattr(extractor.requests, "post", fake_post)
    first = extractor.extract_job_data("Field Service Engineer", "https://example.de/job/1", "evidence " * 80)
    assert first["verification_status"] == "REVIEW"
    assert calls == ["bad-404", "bad-400", "limited-429"]

    second = extractor.extract_job_data("Medical Technician", "https://example.de/job/2", "evidence " * 80)
    assert second["verification_status"] == "REVIEW"
    assert calls == ["bad-404", "bad-400", "limited-429"]
    assert set(extractor.RUN_STATS["disabled_models"]) == {"bad-404", "bad-400", "limited-429"}
