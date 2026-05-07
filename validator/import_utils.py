from collections import Counter
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from django.core.exceptions import ImproperlyConfigured

from atp_tracker.env import load_env_file
from validator.models import SheetRow
from validator.sheets import GoogleSheetSource


BASE_DIR = Path(__file__).resolve().parent.parent
load_env_file(BASE_DIR / '.env')

DEFAULT_GOOGLE_SHEET_ID = '1fYbmCnPlKaEWXIoXTOvrFwSf6R-WSgxIVdpVRtVxz38'
DEFAULT_GOOGLE_SHEET_GID = 1067274700
NOKIA_WORKSHEET_NAME = 'Nokia_ATP_Data'
DEFAULT_SERVICE_ACCOUNT_JSON = BASE_DIR / 'service-account.json'


def get_sheet_credentials() -> Tuple[str, str]:
    sheet_id = os.environ.get('GOOGLE_SHEET_ID') or DEFAULT_GOOGLE_SHEET_ID
    credentials_json = os.environ.get('GOOGLE_SERVICE_ACCOUNT_JSON') or str(DEFAULT_SERVICE_ACCOUNT_JSON)
    if not sheet_id:
        raise ImproperlyConfigured(
            'GOOGLE_SHEET_ID must be set in the environment or configured in import_utils.py.'
        )
    if not credentials_json or not Path(credentials_json).exists():
        raise ImproperlyConfigured(
            'GOOGLE_SERVICE_ACCOUNT_JSON must point to a valid service account JSON file.'
        )
    return sheet_id, credentials_json


def _normalize_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _extract_row_key(row: Dict[str, Any]) -> Optional[str]:
    if not isinstance(row, dict):
        return None

    normalized = {str(k).strip().lower(): v for k, v in row.items()}
    candidates = [
        'olt name',
        'olt_name',
        'site name',
        'site_name',
        'hostname',
        'host name',
        'host_name',
        'serial',
        'id',
    ]

    for candidate in candidates:
        if candidate in normalized and normalized[candidate] is not None:
            return _normalize_str(normalized[candidate])

    for key, value in normalized.items():
        if 'olt' in key and 'name' in key and value is not None:
            return _normalize_str(value)
        if 'site' in key and 'name' in key and value is not None:
            return _normalize_str(value)
        if 'host' in key and 'name' in key and value is not None:
            return _normalize_str(value)
        if 'model' in key and value is not None:
            return _normalize_str(value)

    return None


def import_google_sheet_rows(
    sheet_id: Optional[str] = None,
    credentials_json: Optional[str] = None,
    worksheet_name: str = 'Sheet1',
    gid: Optional[int] = None,
) -> int:
    if sheet_id is None or credentials_json is None:
        default_sheet_id, default_credentials_json = get_sheet_credentials()
        sheet_id = sheet_id or default_sheet_id
        credentials_json = credentials_json or default_credentials_json
    if gid is None and worksheet_name == 'Sheet1':
        gid = int(os.environ.get('GOOGLE_SHEET_GID') or DEFAULT_GOOGLE_SHEET_GID)

    source = GoogleSheetSource(
        spreadsheet_id=sheet_id,
        credentials_json=credentials_json,
        worksheet_name=worksheet_name,
        gid=gid,
    )
    worksheet = source.worksheet()
    records: List[Dict[str, Any]] = worksheet.get_all_records()
    actual_sheet_name = worksheet.title
    source_filter = {
        'spreadsheet_id': sheet_id,
        'gid': gid,
    }
    if gid is None:
        source_filter['worksheet_name'] = actual_sheet_name

    if not records:
        SheetRow.objects.filter(**source_filter).delete()
        return 0

    existing_rows = list(SheetRow.objects.filter(**source_filter))
    existing_by_key = {row.row_key: row for row in existing_rows if row.row_key}
    existing_by_row = {row.row_number: row for row in existing_rows}
    keep_ids = set()
    imported = 0
    incoming_rows = []

    for row_number, row in enumerate(records, start=2):
        if not any(str(value).strip() for value in row.values()):
            continue

        row_key = _extract_row_key(row)
        incoming_rows.append((row_number, row, row_key))

    row_key_counts = Counter(row_key for _, _, row_key in incoming_rows if row_key)

    for row_number, row, row_key in incoming_rows:
        existing = None
        if row_key and row_key_counts[row_key] == 1:
            existing = existing_by_key.get(row_key)
        if existing is None:
            existing = existing_by_row.get(row_number)

        if existing:
            existing.worksheet_name = actual_sheet_name
            existing.row_number = row_number
            existing.row_key = row_key
            existing.data = row
            existing.save()
            keep_ids.add(existing.id)
            imported += 1
        else:
            created = SheetRow.objects.create(
                spreadsheet_id=sheet_id,
                worksheet_name=actual_sheet_name,
                gid=gid,
                row_number=row_number,
                row_key=row_key,
                data=row,
            )
            keep_ids.add(created.id)
            imported += 1

    if keep_ids:
        SheetRow.objects.filter(**source_filter).exclude(id__in=keep_ids).delete()

    return imported
