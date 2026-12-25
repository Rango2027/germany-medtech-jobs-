import json
import os
import re
from typing import Dict, List, Set
import gspread
from google.oauth2.service_account import Credentials
from openpyxl import Workbook
from src.config import GOOGLE_SA_JSON, GOOGLE_SHEET_ID, HEADERS, TABS

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

META_TAB = "META"


class SheetsManager:
    def __init__(self):
        if not GOOGLE_SA_JSON or not GOOGLE_SHEET_ID:
            raise ValueError("Google Sheets credentials or Sheet ID missing.")
        creds_dict = json.loads(GOOGLE_SA_JSON)
        creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
        self.client = gspread.authorize(creds)
        self.spreadsheet = self.client.open_by_key(GOOGLE_SHEET_ID)
        self._ensure_tabs_and_headers()

    def _ensure_tabs_and_headers(self):
        existing_titles = {ws.title: ws for ws in self.spreadsheet.worksheets()}
        for tab_name in TABS:
            if tab_name not in existing_titles:
                ws = self.spreadsheet.add_worksheet(title=tab_name, rows=1000, cols=len(HEADERS))
            else:
                ws = existing_titles[tab_name]

            if ws.row_values(1) != HEADERS:
                ws.update("A1", [HEADERS])
                ws.freeze(rows=1)
                ws.set_basic_filter(1, 1, 1000, len(HEADERS))

        if META_TAB not in existing_titles:
            meta_ws = self.spreadsheet.add_worksheet(title=META_TAB, rows=50, cols=2)
            meta_ws.update("A1:B4", [
                ["key", "value"],
                ["next_query_index", "0"],
                ["resume_since_date", ""],
                ["last_run_tehran", ""],
            ])

    def get_meta_state(self) -> Dict[str, str]:
        ws = self.spreadsheet.worksheet(META_TAB)
        rows = ws.get_all_values()
        state: Dict[str, str] = {}
        for row in rows[1:]:
            if len(row) >= 2 and row[0].strip():
                state[row[0].strip()] = row[1].strip()
        return state

    def update_meta_state(self, updates: Dict[str, str]) -> None:
        current = self.get_meta_state()
        current.update(updates)
        ordered_keys = ["next_query_index", "resume_since_date", "last_run_tehran"]
        extra_keys = sorted(k for k in current.keys() if k not in ordered_keys)
        rows = [["key", "value"]]
        for k in ordered_keys + extra_keys:
            rows.append([k, str(current.get(k, ""))])
        ws = self.spreadsheet.worksheet(META_TAB)
        ws.clear()
        ws.update(f"A1:B{len(rows)}", rows)

    def get_existing_urls(self) -> Set[str]:
        ws = self.spreadsheet.worksheet("ALL JOBS")
        url_col_idx = HEADERS.index("Job URL") + 1
        urls = ws.col_values(url_col_idx)[1:]
        return {u.strip().lower() for u in urls if u.strip()}

    def get_latest_seen_date(self) -> str:
        ws = self.spreadsheet.worksheet("ALL JOBS")
        pub_col = ws.col_values(1)[1:]
        dates = [v[:10] for v in pub_col if len(v) >= 10 and v[:4].isdigit()]
        return max(dates) if dates else ""

    def insert_jobs_top(self, tab_name: str, rows: List[List[str]]):
        if not rows:
            return
        ws = self.spreadsheet.worksheet(tab_name)
        ws.insert_rows(rows, row=2, value_input_option="USER_ENTERED")
        last_row = len(ws.get_all_values())
        if last_row > 2:
            ws.sort((1, "des"), range=f"A2:O{last_row}")

    def export_all_sheets_to_xlsx(self, output_path: str) -> str:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        wb = Workbook()
        default_sheet = wb.active
        first = True

        for ws in self.spreadsheet.worksheets():
            safe_title = re.sub(r"[\\/*?:\[\]]", "_", ws.title)[:31] or "Sheet"
            target_ws = default_sheet if first else wb.create_sheet(title=safe_title)
            if first:
                target_ws.title = safe_title
                first = False

            values = ws.get_all_values()
            for row in values:
                target_ws.append(row)

        wb.save(output_path)
        return output_path
