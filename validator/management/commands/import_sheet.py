import os
from typing import Any, Dict

from django.core.management.base import BaseCommand, CommandError

from validator.import_utils import import_google_sheet_rows


class Command(BaseCommand):
    help = 'Import Google Sheet rows into the local database as JSON records.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--sheet-id',
            help='Google Sheet ID to import from.',
        )
        parser.add_argument(
            '--worksheet',
            default='Sheet1',
            help='Worksheet/tab name to read from.',
        )
        parser.add_argument(
            '--gid',
            type=int,
            help='Worksheet GID (from URL) to read from.',
        )
        parser.add_argument(
            '--credentials',
            help='Path to the Google service account JSON credentials file.',
        )

    def handle(self, *args: Any, **options: Dict[str, Any]) -> None:
        sheet_id = options['sheet_id'] or os.environ.get('GOOGLE_SHEET_ID')
        credentials = options['credentials'] or os.environ.get('GOOGLE_SERVICE_ACCOUNT_JSON')
        worksheet_name = options['worksheet']
        gid = options['gid']

        if not sheet_id:
            raise CommandError('A Google Sheet ID is required via --sheet-id or GOOGLE_SHEET_ID.')
        if not credentials:
            raise CommandError('Service account credentials are required via --credentials or GOOGLE_SERVICE_ACCOUNT_JSON.')

        imported = import_google_sheet_rows(
            sheet_id=sheet_id,
            credentials_json=credentials,
            worksheet_name=worksheet_name,
            gid=gid,
        )

        if imported == 0:
            self.stdout.write(self.style.WARNING('No rows found in the sheet.'))
            return

        self.stdout.write(self.style.SUCCESS(f'Imported or updated {imported} rows from Google Sheet.'))
