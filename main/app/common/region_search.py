"""지역으로 좁혀 찾는 목록 화면의 베이스 클래스. 프로그램과 시설 현황이 상속한다."""
from django.core.paginator import Paginator

from app.framework.config import conf
from app.framework.web.views import ScreenView

from .region_scope import region_district_map


class RegionSearchMixin:
    """화면과 엑셀이 같은 검색 조건을 쓰게 한다."""

    search_keys = ()

    def get_region_scope(self):
        raise NotImplementedError

    def get_params(self):
        params = {key: self.request.GET.get(key, '') for key in self.search_keys}
        return self.get_region_scope().normalize_params(params)


class RegionListView(RegionSearchMixin, ScreenView):
    """검색 조건, 지역 선택 목록, 쪽 나누기처럼 목록 화면이 함께 쓰는 값을 만든다."""

    repository = None

    def list_context(self, catalogue, rows, params):
        """`catalogue`는 선택 목록을 만들 전체 자료, `rows`는 검색 결과이다."""
        scope = self.get_region_scope()
        # One pass over the catalogue feeds both the cascading select and its JSON copy.
        districts = region_district_map(catalogue)
        return {
            'params': params,
            'page_obj': Paginator(rows, conf.PAGE_SIZE).get_page(self.request.GET.get('page')),
            'region_filter_enabled': scope.selectable,
            'region_district_map': districts,
            'districts': scope.district_options(districts, params['region']),
            'load_report': self.repository.load_report(),
            'export_limit': conf.EXPORT_ROW_LIMIT,
        }
