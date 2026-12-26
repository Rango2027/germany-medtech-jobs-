import json
import os
import re
from typing import Dict, List, Set
import gspread
from gspread.utils import rowcol_to_a1
from google.oauth2.service_account import Credentials
from openpyxl import Workbook
from src.config import GOOGLE_SA_JSON, GOOGLE_SHEET_ID, HEADERS, REVIEW_HEADERS, REVIEW_TAB, TABS
from src.job_rules import canonical_url

SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
META_TAB = "META"

class SheetsManager:
    def __init__(self):
        if not GOOGLE_SA_JSON or not GOOGLE_SHEET_ID:
            raise ValueError("Google Sheets credentials or Sheet ID missing.")
        creds = Credentials.from_service_account_info(json.loads(GOOGLE_SA_JSON), scopes=SCOPES)
        self.client = gspread.authorize(creds)
        self.spreadsheet = self.client.open_by_key(GOOGLE_SHEET_ID)
        self._ensure_tabs_and_headers()

    def _ensure_header(self, ws, headers):
        if ws.col_count < len(headers):
            ws.add_cols(len(headers) - ws.col_count)
        if ws.row_values(1) != headers:
            ws.update("A1", [headers], value_input_option="RAW")
        ws.freeze(rows=1)
        ws.set_basic_filter(1, 1, max(ws.row_count, 1000), len(headers))
        if headers == HEADERS:
            self._mark_legacy_rows(ws)

    def _mark_legacy_rows(self, ws):
        """Preserve old rows but explicitly label rows not verified by this engine."""
        rows = ws.get_all_values()
        if len(rows) <= 1:
            return
        status_idx = HEADERS.index("Verification Status")
        url_idx = HEADERS.index("Job URL")
        col = rowcol_to_a1(1, status_idx + 1).rstrip("1")
        updates = []
        changed = False
        for row in rows[1:]:
            url = row[url_idx].strip() if len(row) > url_idx else ""
            status = row[status_idx].strip() if len(row) > status_idx else ""
            if url and not status:
                status = "LEGACY_UNVERIFIED"
                changed = True
            updates.append([status])
        if changed:
            ws.update(f"{col}2:{col}{len(rows)}", updates, value_input_option="RAW")

    def _ensure_tabs_and_headers(self):
        existing = {w.title: w for w in self.spreadsheet.worksheets()}
        for name in TABS:
            ws = existing.get(name) or self.spreadsheet.add_worksheet(title=name, rows=1000, cols=len(HEADERS))
            self._ensure_header(ws, HEADERS)
        review = existing.get(REVIEW_TAB) or self.spreadsheet.add_worksheet(title=REVIEW_TAB, rows=1000, cols=len(REVIEW_HEADERS))
        self._ensure_header(review, REVIEW_HEADERS)
        if META_TAB not in existing:
            meta = self.spreadsheet.add_worksheet(title=META_TAB, rows=80, cols=2)
            meta.update("A1:B4", [["key", "value"], ["next_query_index", "0"], ["resume_since_date", ""], ["last_run_tehran", ""]])

    def get_meta_state(self):
        rows = self.spreadsheet.worksheet(META_TAB).get_all_values()
        return {r[0].strip(): r[1].strip() for r in rows[1:] if len(r) >= 2 and r[0].strip()}

    def update_meta_state(self, updates: Dict[str, str]):
        ws = self.spreadsheet.worksheet(META_TAB)
        rows = ws.get_all_values()
        indexes = {r[0].strip(): i for i, r in enumerate(rows, start=1) if r and r[0].strip()}
        for key, value in updates.items():
            if key in indexes:
                ws.update_cell(indexes[key], 2, str(value))
            else:
                ws.append_row([key, str(value)], value_input_option="RAW")

    def get_existing_urls(self) -> Set[str]:
        """Only verified rows suppress a fresh verification pass. Legacy rows remain intact."""
        rows = self.spreadsheet.worksheet("ALL JOBS").get_all_values()
        url_idx = HEADERS.index("Job URL")
        status_idx = HEADERS.index("Verification Status")
        return {
            canonical_url(row[url_idx])
            for row in rows[1:]
            if len(row) > url_idx and row[url_idx].strip()
            and len(row) > status_idx and row[status_idx].strip().upper() == "VERIFIED"
        }

    def get_review_urls(self) -> Set[str]:
        col = HEADERS.index("Job URL") + 1
        return {canonical_url(x) for x in self.spreadsheet.worksheet(REVIEW_TAB).col_values(col)[1:] if x.strip()}

    def mark_review_promoted(self, job_url: str):
        ws = self.spreadsheet.worksheet(REVIEW_TAB)
        url_col = HEADERS.index("Job URL") + 1
        status_col = len(REVIEW_HEADERS)
        target = canonical_url(job_url)
        for row_num, value in enumerate(ws.col_values(url_col)[1:], start=2):
            if canonical_url(value) == target:
                ws.update_cell(row_num, status_col, "Promoted to ALL JOBS")
                break

    def get_latest_seen_date(self):
        vals = self.spreadsheet.worksheet("ALL JOBS").col_values(1)[1:]
        dates = [x[:10] for x in vals if len(x) >= 10 and x[:4].isdigit()]
        return max(dates) if dates else ""

    def insert_jobs_top(self, tab_name: str, rows: List[List[str]]):
        if not rows:
            return
        ws = self.spreadsheet.worksheet(tab_name)
        ws.insert_rows(rows, row=2, value_input_option="USER_ENTERED")
        last = len(ws.get_all_values())
        last_col = rowcol_to_a1(1, len(HEADERS)).rstrip("1")
        ws.sort((1, "des"), range=f"A2:{last_col}{last}")

    def insert_review_rows(self, rows):
        if rows:
            self.spreadsheet.worksheet(REVIEW_TAB).insert_rows(rows, row=2, value_input_option="USER_ENTERED")

    def export_all_sheets_to_xlsx(self, output_path):
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        wb = Workbook()
        first = True
        for source in self.spreadsheet.worksheets():
            title = re.sub(r"[\\/*?:\[\]]", "_", source.title)[:31] or "Sheet"
            target = wb.active if first else wb.create_sheet(title=title)
            if first:
                target.title = title
                first = False
            for row in source.get_all_values():
                target.append(row)
        wb.save(output_path)
        return output_path
