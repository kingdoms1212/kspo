"""지역 현황 분석 요청."""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .region_service import analyze_region


@never_cache
@require_POST
def region_review(request):
    payload, status = analyze_region(request.POST.get('district', ''))
    return JsonResponse(payload, status=status)
