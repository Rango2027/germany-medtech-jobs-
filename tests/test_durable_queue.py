from datetime import datetime, timezone, timedelta

from src.sheets_manager import SheetsManager, QUEUE_HEADERS


def test_queue_identity_is_global_across_incremental_windows():
    a = SheetsManager._queue_id("https://www.example.com/jobs/123?utm_source=x", "2026-11-16")
    b = SheetsManager._queue_id("https://example.com/jobs/123", "2026-12-24")
    assert a == b


def test_query_identity_is_scoped_to_backfill_window():
    a = SheetsManager._query_key("Germany dental technician", "2026-11-16")
    b = SheetsManager._query_key("Germany dental technician", "2026-12-24")
    assert a != b


class FakeWorksheet:
    def __init__(self, rows): self.rows = rows
    def get_all_values(self): return self.rows

class FakeSpreadsheet:
    def __init__(self, ws): self.ws = ws
    def worksheet(self, name): return self.ws


def test_terminal_urls_are_never_returned_to_llm_queue():
    now = datetime.now(timezone.utc).isoformat()
    rows = [QUEUE_HEADERS,
        ["1", "2026-11-16", "q", "query", "u1", "https://a", "A", "", "body", "VERIFIED", "1", "", "{}", "", now, "hash"],
        ["2", "2026-11-16", "q", "query", "u2", "https://b", "B", "", "body", "REVIEW_FINAL", "1", "", "{}", "", now, "hash"],
        ["3", "2026-11-16", "q", "query", "u3", "https://c", "C", "", "body", "RETRY_LATER", "1", "", "", "", now, "hash"],
    ]
    manager = SheetsManager.__new__(SheetsManager)
    manager.spreadsheet = FakeSpreadsheet(FakeWorksheet(rows))
    pending = manager.get_queue_rows("2026-11-16", now)
    assert [x["Queue ID"] for x in pending] == ["3"]


def test_future_retry_cooldown_is_not_processed_early():
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    rows = [QUEUE_HEADERS, ["3", "2026-11-16", "q", "query", "u3", "https://c", "C", "", "body", "RETRY_LATER", "1", future, "", "", future, "hash"]]
    manager = SheetsManager.__new__(SheetsManager)
    manager.spreadsheet = FakeSpreadsheet(FakeWorksheet(rows))
    assert manager.get_queue_rows("2026-11-16", datetime.now(timezone.utc).isoformat()) == []


class WritableWorksheet(FakeWorksheet):
    def append_rows(self, values, value_input_option=None): self.rows.extend(values)
    def append_row(self, value, value_input_option=None): self.rows.append(value)
    def update(self, range_name, values, value_input_option=None):
        row_num = int(''.join(ch for ch in range_name.split(':')[0] if ch.isdigit()))
        self.rows[row_num - 1] = values[0]

class MultiSheetSpreadsheet:
    def __init__(self):
        self.tabs = {"DISCOVERY QUEUE": WritableWorksheet([QUEUE_HEADERS]),
                     "DISCOVERY QUERIES": WritableWorksheet([["Query Key", "Since Date", "Query", "Status", "Result Count", "Last Error", "Updated At"]])}
    def worksheet(self, name): return self.tabs[name]


def test_search_results_are_persisted_once_across_queries_and_dates():
    manager = SheetsManager.__new__(SheetsManager)
    manager.spreadsheet = MultiSheetSpreadsheet()
    hit = {"url": "https://www.example.com/job/123?utm_source=search", "title": "Field Service Engineer", "description": "Apply now"}
    manager.persist_search_results("Query A", "2026-11-16", [hit])
    manager.persist_search_results("Query B", "2026-12-24", [hit])
    queue = manager.spreadsheet.worksheet("DISCOVERY QUEUE").rows
    assert len(queue) == 2  # header + one canonical URL, despite different query/date keys
    assert queue[1][9] == "DISCOVERED"
    queries = manager.spreadsheet.worksheet("DISCOVERY QUERIES").rows
    assert len(queries) == 3  # both query windows have durable SEARCHED markers
    assert all(row[3] == "SEARCHED" for row in queries[1:])
