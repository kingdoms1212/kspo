"""Dashboard controller: request -> service -> template."""
from urllib.parse import urlencode

from app.common.charts import (
    chart_sort, normalized_chart_rows, opposite_sort, pie_chart_data, region_chart_rows,
)
from app.common.regions import SERVICE_REGION
from app.features.ai_review.factory import get_config
from app.features.planning.matching import SPORT_TYPES
from app.features.usage.services import (
    courses_per_facility, dashboard_data, requests_per_course, requests_per_facility,
    requests_per_sport, selected_districts,
)
from app.framework.runtime.diagnostics import request_id, trace
from app.framework.web.views import ScreenView


class DashboardView(ScreenView):
    page = 'dashboard'
    page_template = 'dashboard/index.html'
    fragment_template = 'dashboard/_body.html'

    def get_context(self):
        trace('dashboard.begin', request_id=request_id(self.request))
        region = SERVICE_REGION.display_name
        districts = selected_districts(','.join(self.request.GET.getlist('district')))
        district = ','.join(districts)
        region_sort = chart_sort(self.request.GET.get('region_sort', 'desc'))
        sport_sort = chart_sort(self.request.GET.get('sport_sort', 'desc'))
        context = dashboard_data(region, district) if district else dashboard_data(region)
        trace('dashboard.data.end', request_id=request_id(self.request))
        context['ai_review_mode'] = get_config().mode
        context.setdefault('region_district_options', {})
        context['district_options'] = context.get('region_district_options', {}).get(region, [])
        chart_rows = region_chart_rows(context.get('areas', []), region_sort)
        context['region_chart_rows'] = chart_rows
        context['region_chart_max'] = max((item.get('requests') or 0 for item in chart_rows), default=0)
        context['courses_per_facility'] = courses_per_facility(context.get('facilities'), context.get('courses'))
        context['requests_per_course'] = requests_per_course(context.get('courses'), context.get('requests'))
        context['requests_per_facility'] = requests_per_facility(context.get('facilities'), context.get('requests'))
        context['sport_chart_rows'] = normalized_chart_rows(context.get('sport_rows', []), sport_sort)
        context['requests_per_sport'] = requests_per_sport(context.get('sport_count'), context.get('requests'))
        context['region_pie'] = pie_chart_data(chart_rows, name_label='지역')
        context['sport_pie'] = pie_chart_data(context['sport_chart_rows'], name_label='종목')
        shape_filter = {'district': district} if district else {}
        context.update({
            'planning_sports': list(SPORT_TYPES),
            'selected_region': region, 'selected_district': district, 'selected_districts': districts,
            'region_sort': region_sort, 'sport_sort': sport_sort,
            'region_sort_url': '?' + urlencode({
                'region': region, 'region_sort': opposite_sort(region_sort),
                'sport_sort': sport_sort,
                **shape_filter,
            }),
            'sport_sort_url': '?' + urlencode({
                'region': region, 'region_sort': region_sort,
                'sport_sort': opposite_sort(sport_sort),
                **shape_filter,
            }),
        })
        return context

    def render_screen(self, context):
        trace('dashboard.render.begin', request_id=request_id(self.request))
        response = super().render_screen(context)
        trace('dashboard.render.end', request_id=request_id(self.request))
        return response
