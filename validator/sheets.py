import os
from pathlib import Path
from typing import Any, Dict, List

import gspread
from google.oauth2.service_account import Credentials


GOOGLE_SHEETS_SCOPES = ['https://www.googleapis.com/auth/spreadsheets.readonly']


class GoogleSheetSource:
    """Load Google Sheets rows as a read-only external data source."""

    def __init__(self, spreadsheet_id: str, credentials_json: str | Path, worksheet_name: str = 'Sheet1', gid: int | None = None):
        self.spreadsheet_id = spreadsheet_id
        self.worksheet_name = worksheet_name
        self.gid = gid
        self.credentials_json = Path(credentials_json)
        self.client = self._authorize()

    def _authorize(self) -> gspread.Client:
        credentials = Credentials.from_service_account_file(
            self.credentials_json,
            scopes=GOOGLE_SHEETS_SCOPES,
        )
        return gspread.authorize(credentials)

    def worksheet(self) -> gspread.Worksheet:
        workbook = self.client.open_by_key(self.spreadsheet_id)
        if self.gid is not None:
            return workbook.get_worksheet_by_id(self.gid)
        return workbook.worksheet(self.worksheet_name)

    def get_all_records(self) -> List[Dict[str, Any]]:
        return self.worksheet().get_all_records()

    @classmethod
    def from_env(cls, worksheet_name: str = 'Sheet1', gid: int | None = None) -> 'GoogleSheetSource':
        spreadsheet_id = os.environ.get('GOOGLE_SHEET_ID')
        credentials_json = os.environ.get('GOOGLE_SERVICE_ACCOUNT_JSON')
        if not spreadsheet_id or not credentials_json:
            raise EnvironmentError(
                'Missing GOOGLE_SHEET_ID or GOOGLE_SERVICE_ACCOUNT_JSON environment variables.'
            )
        return cls(spreadsheet_id=spreadsheet_id, credentials_json=credentials_json, worksheet_name=worksheet_name, gid=gid)
