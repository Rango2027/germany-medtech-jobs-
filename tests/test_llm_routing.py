from src.config import OPENROUTER_FREE_MODELS, OPENROUTER_MAX_INPUT_CHARS, OPENROUTER_MAX_OUTPUT_TOKENS, OPENROUTER_MAX_REQUESTS_PER_DAY
from src.llm_extractor import _json_object, _match_score, _source_type, RUN_STATS, set_request_limit

def test_three_free_models_are_prioritized_in_order():
    assert OPENROUTER_FREE_MODELS == [
        "qwen/qwen3.8-27b:free",
        "nvidia/nemotron-3-ultra:free",
        "z-ai/glm-5.3:free",
    ]

def test_llm_budget_preserves_enough_room_for_evidence_and_json():
    assert OPENROUTER_MAX_INPUT_CHARS == 3600
    assert OPENROUTER_MAX_OUTPUT_TOKENS == 600
    assert OPENROUTER_MAX_REQUESTS_PER_DAY == 45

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
