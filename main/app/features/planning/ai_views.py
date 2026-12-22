"""프로그램 설계의 AI 검토 요청. 결과는 저장하지 않고 서명해 브라우저에 돌려준다."""
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from app.features.ai_review.services import review_plan
from app.framework.datafiles.versioned_csv import DataGenerationPending

from .forms import PlanForm
from .review_tokens import review_token


@never_cache
@require_POST
def plan_review(request):
    form = PlanForm(request.POST)
    try:
        if not form.is_valid():
            return JsonResponse({'errors': form.errors}, status=400)
    # [SG003] AI기능 연동 시 예외처리 보완 — CSV 갱신 중에도 JSON 오류 안내를 반환합니다.
    except (DataGenerationPending, OSError):
        return JsonResponse({'error': '기초 자료를 갱신 중입니다. 잠시 후 다시 시도해 주세요.'}, status=503)
    result = review_plan(form.cleaned_data, form.selected, form.statistics, timezone.localtime())
    html = render_to_string('dashboard/_plan_ai_review.html', {'ai_review': result})
    token = review_token(form, result) if result['status'] == 'completed' else ''
    return JsonResponse({'html': html, 'token': token})
