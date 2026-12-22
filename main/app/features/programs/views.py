"""Program page and export controllers."""
from urllib.parse import urlencode

from app.common.region_search import RegionListView, RegionSearchMixin
from app.framework.web.views import ExcelExportView

from . import repository
from .region_scope import get_program_region_scope
from .services import (SORT_LABELS, WEEKDAYS, filter_programs, program_budget_plan,
                       program_district_distribution, program_facility_types,
                       program_regions, program_summary, selected_weekdays)

PAGE_JUMP = 10


class ProgramSearchMixin(RegionSearchMixin):
    search_keys = ('region', 'district', 'facility_type', 'sport', 'target', 'weekday',
                   'program_query', 'facility_query', 'query', 'sort',
                   'sort_direction', 'budget_min', 'budget_max')

    def get_region_scope(self):
        return get_program_region_scope()


class ProgramListView(ProgramSearchMixin, RegionListView):
    page = 'programs'
    page_template = 'programs/index.html'
    fragment_template = 'programs/_results.html'
    repository = repository

    def get_context(self):
        params = self.get_params()
        budget_plan = program_budget_plan(params)
        results = filter_programs(params, budget_plan)
        catalogue = repository.programs()
        weekdays = selected_weekdays(params['weekday'])
        context = self.list_context(catalogue, results, params)
        query = urlencode(params)
        return {
            **context,
            **self._region_context(catalogue),
            **self._page_jumps(context['page_obj']),
            'results': results,
            'result_count': len(results),
            'facility_types': program_facility_types(catalogue),
            # 현재 검색 결과를 시군구 지도에 표시할 프로그램 건수로 집계한다.
            'district_distribution': program_district_distribution(results),
            'budget_plan': budget_plan,
            'scroll_position': self._scroll_position(),
            'sort_labels': SORT_LABELS,
            'weekdays': WEEKDAYS,
            'selected_weekdays': weekdays,
            'weekday_label': ', '.join(weekdays),
            'page_query': query,
            'export_query': query,
            **program_summary(results),
        }

    def _region_context(self, catalogue):
        selectable = self.get_region_scope().selectable
        regions = program_regions(catalogue)
        return {
            'regions': regions,
            'fixed_region': regions[0] if not selectable and len(regions) == 1 else '',
            'program_heading_help': (
                '지역과 종목별로 등록 강좌를 조회하고 비교합니다.'
                if selectable
                else '서울의 시군구와 종목별로 등록 강좌를 조회하고 비교합니다.'
            ),
        }

    @staticmethod
    def _page_jumps(page):
        return {
            'jump_previous_page': max(1, page.number - PAGE_JUMP) if page.has_previous() else None,
            'jump_next_page': (min(page.paginator.num_pages, page.number + PAGE_JUMP)
                               if page.has_next() else None),
        }

    def _scroll_position(self):
        """Echo back the position the search form recorded, digits only."""
        value = self.request.GET.get('_scroll', '')
        return value if value.isdigit() else ''


class ProgramExportView(ProgramSearchMixin, ExcelExportView):
    filename = 'SPORT_INSIGHT_programs.xlsx'
    headers = ('프로그램 ID', '강좌명', '시설', '시설유형', '주소', '지역', '시군구', '전화', '종목',
               '대상', '요일', '시간', '기간', '모집인원', '수강료 원자료', '금액 단위',
               '정류장 도보(분)', '인접 정류장', '홈페이지', '출처')

    def get_rows(self):
        params = self.get_params()
        # The export applies the same budget range the page did.
        return filter_programs(params, program_budget_plan(params))

    def row_values(self, row):
        return [row.id, row.name, row.facility, row.facility_type, row.address, row.region,
                row.district, row.phone, row.sport, row.target, row.weekday, row.time, row.period,
                row.capacity, row.fee, row.fee_unit, row.walk_minutes, row.stop, row.homepage,
                repository.PROGRAM_FILE]
