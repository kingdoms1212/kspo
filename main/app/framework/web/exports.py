"""Shared Excel workbook response; feature modules own export columns."""
from io import BytesIO

from django.http import HttpResponse, HttpResponseBadRequest
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.framework.config import conf

XLSX_CONTENT_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
SHEET_NAME = '조회 결과'
WIDE_HEADERS = frozenset({'주소', '강좌명', '시설명', '기간'})
WIDE_COLUMN_WIDTH = 40
COLUMN_WIDTH = 22
HEADER_FONT = '맑은 고딕'
HEADER_TEXT_COLOR = 'FFFFFF'
HEADER_FILL_COLOR = '04386F'


def over_export_limit(count):
    """Return a refusal when the filtered result is too large to export at once.

    Writing the full programme register takes about two minutes and 25MB, which no
    request should hold open. Refusing beats silently truncating a policy document.
    """
    limit = conf.EXPORT_ROW_LIMIT
    if count <= limit:
        return None
    return HttpResponseBadRequest(
        f'조회 결과 {count:,}건은 한 번에 내보낼 수 있는 {limit:,}건을 넘습니다. '
        '검색 조건을 좁혀 주세요.')


def excel_response(filename, headers, rows):
    """Write filtered rows to XLSX without interpreting source text as formulas.

    Write-only mode keeps cell memory bounded for the full filtered export.
    Text cells preserve leading zeroes in phone numbers and identifiers.
    """
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(SHEET_NAME)
    sheet.freeze_panes = 'A2'
    for index, header in enumerate(headers, 1):
        sheet.column_dimensions[get_column_letter(index)].width = (
            WIDE_COLUMN_WIDTH if header in WIDE_HEADERS else COLUMN_WIDTH)

    header_cells = []
    for header in headers:
        cell = WriteOnlyCell(sheet, value=header)
        cell.data_type = 's'
        cell.font = Font(name=HEADER_FONT, bold=True, color=HEADER_TEXT_COLOR)
        cell.fill = PatternFill('solid', fgColor=HEADER_FILL_COLOR)
        cell.alignment = Alignment(vertical='center')
        header_cells.append(cell)
    sheet.append(header_cells)
    row_count = 1
    for row in rows:
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                # Explicit string type also protects '=...' while preserving the original text.
                cell.data_type = 's'
                cell.number_format = '@'
            cells.append(cell)
        sheet.append(cells)
        row_count += 1
    sheet.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{row_count}'
    buffer = BytesIO()
    workbook.save(buffer)
    response = HttpResponse(buffer.getvalue(), content_type=XLSX_CONTENT_TYPE)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
