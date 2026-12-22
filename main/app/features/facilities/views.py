"""Facility page and export controllers."""
from urllib.parse import urlencode

from django.http import HttpResponseNotFound

from app.common.region_search import RegionListView, RegionSearchMixin
from app.framework.web.views import ExcelExportView

from . import repository
from .region_scope import get_facility_region_scope
from .services import (facility_flags, facility_industries, facility_owners,
                       facility_regions, facility_states, facility_transit,
                       filter_facilities)


class FacilitySearchMixin(RegionSearchMixin):
    search_keys = ('region', 'district', 'industry', 'flag', 'state', 'owner', 'query')

    def get_region_scope(self):
        return get_facility_region_scope()

    def get_params(self):
        """The register keeps closed facilities, so an unfiltered list would present
        35,000 shut sites as if they were open. The operating state defaults to
        `정상운영` and the select shows it, so the narrowing is visible and the
        reader can widen it rather than being silently shown a subset.
        """
        params = super().get_params()
        if 'state' not in self.request.GET:
            params['state'] = repository.OPERATING
        return params

    def get_catalogue(self):
        """고정 지역 모드에서는 화면과 엑셀 모두 현재 배치 대상 지역만 사용한다."""
        return self.get_region_scope().filter_rows(repository.facilities())

    @property
    def selected_id(self):
        return self.request.GET.get('facilityId', '')

    def find_selected(self, rows):
        """상세를 볼 시설. 현재 검색 결과에 없으면 None."""
        return next((row for row in rows if row.id == self.selected_id), None)


class FacilityListView(FacilitySearchMixin, RegionListView):
    page = 'facilities'
    page_template = 'facilities/index.html'
    fragment_template = 'facilities/_workspace.html'
    repository = repository

    def get_context(self):
        catalogue = self.get_catalogue()
        params = self.get_params()
        rows = filter_facilities(catalogue, **params)
        selected = self.find_selected(rows)
        return {
            **self.list_context(catalogue, rows, params),
            'rows': rows,
            'page_query': urlencode({**params, 'facilityId': self.selected_id}),
            'filter_query': urlencode(params),
            'selected': selected,
            'selected_id': self.selected_id,
            'regions': facility_regions(catalogue),
            'industries': facility_industries(catalogue),
            'flags': facility_flags(catalogue),
            'states': facility_states(catalogue),
            'owners': facility_owners(catalogue),
            'transit': facility_transit(selected),
        }


class FacilityExportView(FacilitySearchMixin, ExcelExportView):
    filename = 'SPORT_INSIGHT_facilities.xlsx'
    headers = ('시설 ID', '시설명', '시설구분', '운영상태', '업종', '시설유형', '지역', '시군구', '읍면동',
               '주소', '보유주체', '운영형태', '실내외', '담당부서', '전화', '면적(㎡)', '수용인원',
               '국민체육센터', '홈페이지', '출처')

    def get_rows(self):
        return filter_facilities(self.get_catalogue(), **self.get_params())

    def row_values(self, row):
        return [row.id, row.name, row.flag, row.state, row.industry, row.facility_type, row.region,
                row.district, row.emd, row.address, row.owner, row.operation, row.indoor,
                row.department, row.phone, row.area, row.capacity,
                'Y' if row.national else 'N', row.homepage, repository.FACILITY_FILE]


class FacilityTransitExportView(FacilitySearchMixin, ExcelExportView):
    """선택한 시설 하나의 인접 정류장."""

    filename = 'SPORT_INSIGHT_facility_transit.xlsx'
    headers = ('시설 ID', '시설명', '지역', '시군구', '주소', '교통수단', '정류장·역명',
               '도보 시간(초)', '도보 시간(분)', '도보 거리(m)', '직선 거리(m)', '출처')

    def get(self, request):
        self.selected = self.find_selected(
            filter_facilities(self.get_catalogue(), **self.get_params()))
        if self.selected is None:
            return HttpResponseNotFound('현재 검색 결과에서 시설을 찾을 수 없습니다.')
        return super().get(request)

    def get_rows(self):
        self.linked = facility_transit(self.selected)
        return self.linked['stops']

    def row_values(self, stop):
        site = self.selected
        return [site.id, site.name, site.region, site.district, site.address,
                stop['mode'], stop['name'], stop['seconds'], stop['minutes'],
                stop['walk_distance'], stop['straight_distance'], self.linked['source']]
