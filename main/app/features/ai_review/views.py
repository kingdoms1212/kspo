"""지역 현황 분석 요청."""
from app.framework.web.views import NoStoreView

from .region_service import analyze_region


class RegionReviewView(NoStoreView):
    def post(self, request):
        return self.json(*analyze_region(request.POST.get('district', '')))
