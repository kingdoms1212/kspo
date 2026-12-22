"""프로그램 설계의 AI 검토 요청. 결과는 저장하지 않고 서명해 브라우저에 돌려준다."""
from django.template.loader import render_to_string
from django.utils import timezone

from app.features.ai_review.services import review_plan
from app.framework.datafiles.versioned_csv import DataGenerationPending
from app.framework.web.views import JsonFormView

from .forms import PlanForm
from .review_tokens import review_token


class PlanReviewView(JsonFormView):
    form_class = PlanForm

    def post(self, request):
        return self.submit(request.POST)

    # [SG003] AI기능 연동 시 예외처리 보완 — CSV 갱신 중에도 JSON 오류 안내를 반환합니다.
    def reject_invalid(self, form):
        try:
            return super().reject_invalid(form)
        except (DataGenerationPending, OSError):
            return self.error('기초 자료를 갱신 중입니다. 잠시 후 다시 시도해 주세요.', 503)

    def form_valid(self, form):
        result = review_plan(form.cleaned_data, form.selected, form.statistics, timezone.localtime())
        html = render_to_string('dashboard/_plan_ai_review.html', {'ai_review': result})
        token = review_token(form, result) if result['status'] == 'completed' else ''
        return self.json({'html': html, 'token': token})
