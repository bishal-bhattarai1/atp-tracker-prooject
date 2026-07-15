from collections import Counter
import os

from django.core.exceptions import ImproperlyConfigured
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.html import escape

from validator.import_utils import (
    DEFAULT_GOOGLE_SHEET_GID,
    DEFAULT_GOOGLE_SHEET_ID,
    NOKIA_WORKSHEET_NAME,
    import_google_sheet_rows,
)
from .models import SheetRow


IGNORED_WLINK_COMPARISON_HOSTS = {
    'olt-fx04-01',
    'olt-fx08-01',
    'olt-fx16-01',
    'olt-bsri-01',
    'olt-mini-01',
    'olt-stck-01',
    'olt-bras-01',
    'olt-snkp-01',
}
IGNORED_WLINK_RUNNING_COUNT_HOSTS = {
    'olt-fx04-01',
    'olt-fx08-01',
    'olt-fx16-01',
    'olt-mini-01',
    'olt-stck-01',
    'olt-bras-01',
    'olt-snkp-01',
}
IGNORED_COMPARISON_REMARK = "Lab OLT's"
MODEL_MISMATCH_REMARK = 'Model Mismatch (WLINK vs Nokia)'
ATP_PENDING_TO_SEND_NOKIA_REMARK = 'ATP is Pending to Send Nokia'
NOT_IN_WLINK_REMARK = 'Uninstalled from WLINK, Data Still in Nokia'


def _dashboard_rows(gid=None, worksheet_name=None):
    sheet_id = os.environ.get('GOOGLE_SHEET_ID') or DEFAULT_GOOGLE_SHEET_ID
    rows = SheetRow.objects.filter(spreadsheet_id=sheet_id)
    if gid is not None:
        return rows.filter(gid=gid)
    if worksheet_name:
        return rows.filter(gid__isnull=True, worksheet_name__iexact=worksheet_name)
    return rows


def favicon(request):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="6" fill="#4338ca"/>'
        '<path d="M8 22h16v3H8zM10 7h12l3 12H7z" fill="#fff"/>'
        '<path d="M13 10h6v6h-6z" fill="#a5b4fc"/>'
        '</svg>'
    )
    return HttpResponse(svg, content_type='image/svg+xml')


def _summary_counts(rows, summary_field):
    counts = Counter()
    for row_data in rows.values_list('data', flat=True):
        if not row_data:
            continue
        summary_value = _normalize_summary_value(
            _find_row_value(row_data, summary_field),
            summary_field,
        )
        if summary_value:
            counts[str(summary_value)] += 1
    return counts


def _comparison_token(value):
    if value is None:
        return ''
    return str(value).strip().lower().replace('-', '').replace(' ', '')


def _pair_counts(rows, name_field, product_field):
    counts = Counter()
    display_values = {}

    for row_data in rows.values_list('data', flat=True):
        if not row_data:
            continue

        name = _find_row_value(row_data, name_field)
        product = _normalize_summary_value(
            _find_row_value(row_data, product_field),
            product_field,
        )
        if not name or not product:
            continue

        display_name = str(name).strip()
        display_product = str(product).strip()
        key = (_comparison_token(display_name), _comparison_token(display_product))
        counts[key] += 1
        display_values.setdefault(key, (display_name, display_product))

    return counts, display_values


def _field_value_counts(rows, field_name):
    counts = Counter()
    display_values = {}

    for row_data in rows.values_list('data', flat=True):
        value = _find_row_value(row_data, field_name)
        if not value:
            continue

        display_value = str(value).strip()
        key = _comparison_token(display_value)
        counts[key] += 1
        display_values.setdefault(key, display_value)

    return [
        {
            'site_name': display_values[key],
            'count': count,
        }
        for key, count in counts.most_common()
        if count > 1
    ]


def _filter_pair_counts(pair_counts, pair_display, ignored_names):
    ignored_tokens = {_comparison_token(name) for name in ignored_names}
    filtered_counts = Counter()
    filtered_display = {}

    for key, count in pair_counts.items():
        name, product = pair_display[key]
        if _comparison_token(name) in ignored_tokens:
            continue
        filtered_counts[key] = count
        filtered_display[key] = (name, product)

    return filtered_counts, filtered_display


def _group_pairs_by_name(pair_counts, pair_display):
    groups = {}
    for key, count in pair_counts.items():
        name_token, product_token = key
        name, product = pair_display[key]
        group = groups.setdefault(
            name_token,
            {
                'name': name,
                'products': Counter(),
                'product_display': {},
            },
        )
        group['products'][product_token] += count
        group['product_display'].setdefault(product_token, product)
    return groups


def _ignored_wlink_count(rows, ignored_hosts=None):
    ignored_hosts = ignored_hosts or IGNORED_WLINK_COMPARISON_HOSTS
    ignored_tokens = {
        _comparison_token(name) for name in ignored_hosts
    }
    count = 0
    for row_data in rows.values_list('data', flat=True):
        hostname = _find_row_value(row_data, 'hostname')
        if _comparison_token(hostname) in ignored_tokens:
            count += 1
    return count


def _build_home_context(
    *,
    title='Worlink ATP Tracker',
    copy='A clean interface for imported OLT data from Google Sheets. See what is already synced and explore the latest rows imported from your shared sheet.',
    sync_url='/sync-sheet/',
    rows_url='/worldlink-atp/sheet-rows/',
    status_message=None,
    gid=DEFAULT_GOOGLE_SHEET_GID,
    worksheet_name=None,
    summary_field='model',
    summary_label='Model',
):
    rows = _dashboard_rows(gid=gid, worksheet_name=worksheet_name)
    total_olts = rows.count()
    model_counts = _summary_counts(rows, summary_field)
    current_running_olt_count = None
    nokia_duplicate_site_rows = []
    if gid == DEFAULT_GOOGLE_SHEET_GID:
        current_running_olt_count = total_olts - _ignored_wlink_count(
            rows,
            IGNORED_WLINK_RUNNING_COUNT_HOSTS,
        )
    if worksheet_name == NOKIA_WORKSHEET_NAME:
        nokia_duplicate_site_rows = _field_value_counts(rows, 'site name')

    model_summary = [
        {'label': summary_value, 'count': count}
        for summary_value, count in model_counts.most_common()
    ]

    return {
        'dashboard_title': title,
        'dashboard_copy': copy,
        'sync_url': sync_url,
        'rows_url': rows_url,
        'summary_label': summary_label,
        'total_olts': total_olts,
        'current_running_olt_count': current_running_olt_count,
        'model_summary': model_summary,
        'nokia_duplicate_site_rows': nokia_duplicate_site_rows,
        'status_message': status_message,
    }


def _find_row_value(row_data, field_name):
    if not isinstance(row_data, dict):
        return None

    target = str(field_name).strip().lower()
    normalized = {str(key).strip().lower(): value for key, value in row_data.items()}
    if target in normalized:
        return normalized[target]
    for key, value in normalized.items():
        if target in key and value is not None:
            return value
    return None


def _normalize_summary_value(value, field_name):
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    normalized_text = text.lower().replace('-', '').replace(' ', '')
    if str(field_name).strip().lower() == 'product':
        product_aliases = {
            '7360isamfx4': '7360 ISAM FX-4',
            '7360isamfx8': '7360 ISAM FX-8',
        }
        return product_aliases.get(normalized_text, text)

    return text


def _find_model_value(row_data):
    if not isinstance(row_data, dict):
        return None

    normalized = {str(key).strip().lower(): value for key, value in row_data.items()}
    if 'model' in normalized:
        return normalized['model']
    for key, value in normalized.items():
        if 'model' in key and value is not None:
            return value
    return None


def home(request):
    return render(request, 'validator/home.html', _build_home_context())


def sync_sheet(request):
    try:
        imported = import_google_sheet_rows()
        status_message = f'Synced {imported} rows from the Google Sheet. Dashboard updated.'
    except (ImproperlyConfigured, EnvironmentError):
        status_message = 'Could not sync Google Sheet. Check credentials and sheet configuration.'

    return render(request, 'validator/home.html', _build_home_context(status_message=status_message))


def nokia_dashboard(request):
    return render(
        request,
        'validator/home.html',
        _build_home_context(
            title='NOKIA SIDE ATP Tracker',
            copy='A clean interface for imported Nokia ATP data from the Nokia_ATP_Data sheet tab.',
            sync_url='/nokia-atp/sync/',
            rows_url='/nokia-atp/sheet-rows/',
            gid=None,
            worksheet_name=NOKIA_WORKSHEET_NAME,
            summary_field='product',
            summary_label='Product',
        ),
    )


def sync_nokia_sheet(request):
    try:
        imported = import_google_sheet_rows(worksheet_name=NOKIA_WORKSHEET_NAME, gid=None)
        status_message = f'Synced {imported} rows from {NOKIA_WORKSHEET_NAME}. Dashboard updated.'
    except (ImproperlyConfigured, EnvironmentError):
        status_message = 'Could not sync Nokia sheet. Check credentials and the Nokia_ATP_Data tab name.'

    return render(
        request,
        'validator/home.html',
        _build_home_context(
            title='NOKIA SIDE ATP Tracker',
            copy='A clean interface for imported Nokia ATP data from the Nokia_ATP_Data sheet tab.',
            sync_url='/nokia-atp/sync/',
            rows_url='/nokia-atp/sheet-rows/',
            status_message=status_message,
            gid=None,
            worksheet_name=NOKIA_WORKSHEET_NAME,
            summary_field='product',
            summary_label='Product',
        ),
    )


def analytics_dashboard(request):
    worldlink_rows = _dashboard_rows(gid=DEFAULT_GOOGLE_SHEET_GID)
    nokia_rows = _dashboard_rows(gid=None, worksheet_name=NOKIA_WORKSHEET_NAME)
    worldlink_counts = _summary_counts(worldlink_rows, 'model')
    nokia_counts = _summary_counts(nokia_rows, 'product')
    nokia_duplicate_site_rows = _field_value_counts(nokia_rows, 'site name')
    worldlink_pair_counts, worldlink_pair_display = _pair_counts(worldlink_rows, 'hostname', 'model')
    nokia_pair_counts, nokia_pair_display = _pair_counts(nokia_rows, 'site name', 'product')
    ignored_tokens = {
        _comparison_token(name) for name in IGNORED_WLINK_COMPARISON_HOSTS
    }
    ignored_rows = []
    for pair, worldlink_count in worldlink_pair_counts.items():
        name, product = worldlink_pair_display[pair]
        if _comparison_token(name) not in ignored_tokens:
            continue
        nokia_count = nokia_pair_counts.get(pair, 0)
        ignored_rows.append(
            {
                'hostname': name,
                'wlink_model': product,
                'nokia_product': product,
                'worldlink_count': worldlink_count,
                'nokia_count': nokia_count,
                'difference': worldlink_count - nokia_count,
                'remarks': IGNORED_COMPARISON_REMARK,
            }
        )
    ignored_rows.sort(
        key=lambda row: (
            row['hostname'].lower(),
            row['wlink_model'].lower(),
            row['nokia_product'].lower(),
        ),
    )
    worldlink_pair_counts, worldlink_pair_display = _filter_pair_counts(
        worldlink_pair_counts,
        worldlink_pair_display,
        IGNORED_WLINK_COMPARISON_HOSTS,
    )
    nokia_pair_counts, nokia_pair_display = _filter_pair_counts(
        nokia_pair_counts,
        nokia_pair_display,
        IGNORED_WLINK_COMPARISON_HOSTS,
    )
    worldlink_name_groups = _group_pairs_by_name(worldlink_pair_counts, worldlink_pair_display)
    nokia_name_groups = _group_pairs_by_name(nokia_pair_counts, nokia_pair_display)
    all_names = sorted(set(worldlink_name_groups) | set(nokia_name_groups))
    all_labels = sorted(set(worldlink_counts) | set(nokia_counts))
    selected_remark = request.GET.get('remarks', '').strip()
    remark_options = [
        NOT_IN_WLINK_REMARK,
        ATP_PENDING_TO_SEND_NOKIA_REMARK,
        MODEL_MISMATCH_REMARK,
        IGNORED_COMPARISON_REMARK,
    ]
    if selected_remark not in remark_options:
        selected_remark = ''

    comparison_rows = []
    for name_token in all_names:
        worldlink_group = worldlink_name_groups.get(name_token)
        nokia_group = nokia_name_groups.get(name_token)

        if worldlink_group and not nokia_group:
            for product_token, worldlink_count in worldlink_group['products'].items():
                product = worldlink_group['product_display'][product_token]
                comparison_rows.append(
                    {
                        'hostname': worldlink_group['name'],
                        'wlink_model': product,
                        'nokia_product': '-',
                        'worldlink_count': worldlink_count,
                        'nokia_count': 0,
                        'difference': worldlink_count,
                        'remarks': ATP_PENDING_TO_SEND_NOKIA_REMARK,
                    }
                )
            continue

        if nokia_group and not worldlink_group:
            for product_token, nokia_count in nokia_group['products'].items():
                product = nokia_group['product_display'][product_token]
                comparison_rows.append(
                    {
                        'hostname': nokia_group['name'],
                        'wlink_model': '-',
                        'nokia_product': product,
                        'worldlink_count': 0,
                        'nokia_count': nokia_count,
                        'difference': -nokia_count,
                        'remarks': NOT_IN_WLINK_REMARK,
                    }
                )
            continue

        worldlink_only_products = worldlink_group['products'] - nokia_group['products']
        nokia_only_products = nokia_group['products'] - worldlink_group['products']
        if worldlink_only_products or nokia_only_products:
            wlink_models = [
                worldlink_group['product_display'][product_token]
                for product_token in sorted(worldlink_only_products)
            ]
            nokia_products = [
                nokia_group['product_display'][product_token]
                for product_token in sorted(nokia_only_products)
            ]
            worldlink_count = sum(worldlink_only_products.values())
            nokia_count = sum(nokia_only_products.values())
            comparison_rows.append(
                {
                    'hostname': worldlink_group['name'],
                    'wlink_model': ', '.join(wlink_models) if wlink_models else '-',
                    'nokia_product': ', '.join(nokia_products) if nokia_products else '-',
                    'worldlink_count': worldlink_count,
                    'nokia_count': nokia_count,
                    'difference': worldlink_count - nokia_count,
                    'remarks': MODEL_MISMATCH_REMARK,
                }
            )
    comparison_rows.sort(
        key=lambda row: (
            row['hostname'].lower(),
            row['wlink_model'].lower(),
            row['nokia_product'].lower(),
            row['remarks'],
        ),
    )
    if selected_remark == IGNORED_COMPARISON_REMARK:
        comparison_rows = ignored_rows
    elif selected_remark:
        comparison_rows = [
            row for row in comparison_rows if row['remarks'] == selected_remark
        ]

    difference_rows = []
    for label in all_labels:
        worldlink_count = worldlink_counts.get(label, 0)
        nokia_count = nokia_counts.get(label, 0)
        if worldlink_count == nokia_count:
            continue
        difference_rows.append(
            {
                'label': label,
                'worldlink_count': worldlink_count,
                'nokia_count': nokia_count,
                'difference': worldlink_count - nokia_count,
            }
        )
    difference_rows.sort(
        key=lambda row: max(row['worldlink_count'], row['nokia_count']),
        reverse=True,
    )

    worldlink_total = worldlink_rows.count()
    nokia_total = nokia_rows.count()
    ignored_wlink_total = _ignored_wlink_count(
        worldlink_rows,
        IGNORED_WLINK_RUNNING_COUNT_HOSTS,
    )
    comparison_worldlink_total = sum(row['worldlink_count'] for row in comparison_rows)
    comparison_nokia_total = sum(row['nokia_count'] for row in comparison_rows)
    difference_worldlink_total = sum(row['worldlink_count'] for row in difference_rows)
    difference_nokia_total = sum(row['nokia_count'] for row in difference_rows)

    combined_total = worldlink_total + nokia_total
    if combined_total:
        worldlink_share = round(worldlink_total * 100 / combined_total, 1)
        nokia_share = round(100 - worldlink_share, 1)
    else:
        worldlink_share = 0
        nokia_share = 0
    total_difference = worldlink_total - nokia_total

    if request.GET.get('download') == 'model_product_comparison':
        response = HttpResponse(content_type='application/vnd.ms-excel; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="model_product_comparison.xls"'
        response.write(
            '<html><head><meta charset="utf-8"></head><body>'
            '<table border="1">'
            '<thead><tr>'
            '<th>HOSTNAME / Site Name</th>'
            '<th>Wlink MODEL</th>'
            '<th>Nokia Product</th>'
            '<th>WorldLink</th>'
            '<th>Nokia</th>'
            '<th>Difference</th>'
            '<th>Remarks</th>'
            '</tr></thead><tbody>'
        )
        for row in comparison_rows:
            response.write(
                '<tr>'
                f'<td>{escape(row["hostname"])}</td>'
                f'<td>{escape(row["wlink_model"])}</td>'
                f'<td>{escape(row["nokia_product"])}</td>'
                f'<td>{row["worldlink_count"]}</td>'
                f'<td>{row["nokia_count"]}</td>'
                f'<td>{row["difference"]}</td>'
                f'<td>{escape(row["remarks"])}</td>'
                '</tr>'
            )
        response.write(
            '<tr>'
            '<td><strong>Unmatched Total</strong></td>'
            '<td></td>'
            '<td></td>'
            f'<td><strong>{comparison_worldlink_total}</strong></td>'
            f'<td><strong>{comparison_nokia_total}</strong></td>'
            f'<td><strong>{comparison_worldlink_total - comparison_nokia_total}</strong></td>'
            '<td></td>'
            '</tr>'
            '</tbody></table></body></html>'
        )
        return response

    return render(
        request,
        'validator/analytics.html',
        {
            'worldlink_total': worldlink_total,
            'current_running_olt_count': worldlink_total - ignored_wlink_total,
            'nokia_total': nokia_total,
            'total_difference': total_difference,
            'total_difference_abs': abs(total_difference),
            'worldlink_share': worldlink_share,
            'nokia_share': nokia_share,
            'worldlink_distinct': len(worldlink_counts),
            'nokia_distinct': len(nokia_counts),
            'common_count': len(set(worldlink_counts) & set(nokia_counts)),
            'worldlink_only': len(set(worldlink_counts) - set(nokia_counts)),
            'nokia_only': len(set(nokia_counts) - set(worldlink_counts)),
            'comparison_rows': comparison_rows,
            'selected_remark': selected_remark,
            'remark_options': remark_options,
            'comparison_worldlink_total': comparison_worldlink_total,
            'comparison_nokia_total': comparison_nokia_total,
            'comparison_total_difference': comparison_worldlink_total - comparison_nokia_total,
            'difference_rows': difference_rows,
            'difference_worldlink_total': difference_worldlink_total,
            'difference_nokia_total': difference_nokia_total,
            'difference_total': difference_worldlink_total - difference_nokia_total,
            'nokia_duplicate_site_count': len(nokia_duplicate_site_rows),
            'nokia_duplicate_site_rows': nokia_duplicate_site_rows,
            'top_worldlink': [
                {'label': label, 'count': count}
                for label, count in worldlink_counts.most_common(8)
            ],
            'top_nokia': [
                {'label': label, 'count': count}
                for label, count in nokia_counts.most_common(8)
            ],
        },
    )


def _paginate_rows(request, rows, per_page=50):
    paginator = Paginator(rows, per_page)
    page_number = request.GET.get('page', 1)

    try:
        paged_rows = paginator.page(page_number)
    except PageNotAnInteger:
        paged_rows = paginator.page(1)
    except EmptyPage:
        paged_rows = paginator.page(paginator.num_pages)

    return paged_rows


def reimport_sheet(request):
    status_message = None
    try:
        imported = import_google_sheet_rows()
        status_message = f'Synced {imported} rows from the Google Sheet.'
    except (ImproperlyConfigured, EnvironmentError):
        status_message = 'Could not sync Google Sheet. Check credentials and sheet configuration.'

    rows = SheetRow.objects.order_by('row_number', 'imported_at')
    paged_rows = _paginate_rows(request, rows)
    total_rows = rows.count()

    return render(
        request,
        'validator/sheet_rows.html',
        {
            'rows': paged_rows,
            'total_rows': total_rows,
            'status_message': status_message,
        },
    )


def _render_sheet_rows(request, rows, title, subtitle, refresh_url, status_message=None):
    rows = rows.order_by('row_number', 'imported_at')
    paged_rows = _paginate_rows(request, rows)
    total_rows = rows.count()
    return render(
        request,
        'validator/sheet_rows.html',
        {
            'rows': paged_rows,
            'total_rows': total_rows,
            'page_title': title,
            'subtitle': subtitle,
            'refresh_url': refresh_url,
            'status_message': status_message,
        },
    )


def worldlink_sheet_rows(request):
    return _render_sheet_rows(
        request,
        _dashboard_rows(gid=DEFAULT_GOOGLE_SHEET_GID),
        'WorldLink Imported Sheet Rows',
        'Review only WorldLink ATP rows imported from the Google Sheet.',
        '/worldlink-atp/sheet-rows/reimport/',
    )


def reimport_worldlink_sheet_rows(request):
    try:
        imported = import_google_sheet_rows()
        status_message = f'Synced {imported} WorldLink rows from the Google Sheet.'
    except (ImproperlyConfigured, EnvironmentError):
        status_message = 'Could not sync WorldLink sheet. Check credentials and sheet configuration.'

    return _render_sheet_rows(
        request,
        _dashboard_rows(gid=DEFAULT_GOOGLE_SHEET_GID),
        'WorldLink Imported Sheet Rows',
        'Review only WorldLink ATP rows imported from the Google Sheet.',
        '/worldlink-atp/sheet-rows/reimport/',
        status_message=status_message,
    )


def nokia_sheet_rows(request):
    return _render_sheet_rows(
        request,
        _dashboard_rows(gid=None, worksheet_name=NOKIA_WORKSHEET_NAME),
        'Nokia Imported Sheet Rows',
        'Review only Nokia ATP rows imported from the Nokia_ATP_Data sheet tab.',
        '/nokia-atp/sheet-rows/reimport/',
    )


def reimport_nokia_sheet_rows(request):
    try:
        imported = import_google_sheet_rows(worksheet_name=NOKIA_WORKSHEET_NAME, gid=None)
        status_message = f'Synced {imported} Nokia rows from {NOKIA_WORKSHEET_NAME}.'
    except (ImproperlyConfigured, EnvironmentError):
        status_message = 'Could not sync Nokia sheet. Check credentials and the Nokia_ATP_Data tab name.'

    return _render_sheet_rows(
        request,
        _dashboard_rows(gid=None, worksheet_name=NOKIA_WORKSHEET_NAME),
        'Nokia Imported Sheet Rows',
        'Review only Nokia ATP rows imported from the Nokia_ATP_Data sheet tab.',
        '/nokia-atp/sheet-rows/reimport/',
        status_message=status_message,
    )


def sheet_rows(request):
    rows = SheetRow.objects.order_by('row_number', 'imported_at')
    paged_rows = _paginate_rows(request, rows)
    total_rows = rows.count()
    return render(
        request,
        'validator/sheet_rows.html',
        {
            'rows': paged_rows,
            'total_rows': total_rows,
            'page_title': 'All Imported Sheet Rows',
            'subtitle': 'Review all rows imported from the shared Google Sheet.',
            'refresh_url': '/sheet-rows/reimport/',
        },
    )
