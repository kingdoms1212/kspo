"""Validated plan previews and signed browser-held results; no server persistence."""
from django.core.paginator import Paginator
from django.core.signing import BadSignature
from django.shortcuts import render
from django.utils import timezone

from app.features.facilities.services import facility_transit
from app.framework.config import conf
from app.framework.web.views import JsonFormView, NoStoreView
from app.templatetags.assets import centre_photo

from .forms import PlanForm, ScopeForm
from .matching import candidates, facility_token
from .reports import report_context, report_summary
from .review_tokens import review_from_token
from .snapshots import InvalidSnapshot, decode_snapshot, encode_snapshot

MAX_QUERY_LENGTH = 100


class RestoreView(NoStoreView):
    """브라우저가 보관한 결과의 서명을 확인한다. CSV 재조회나 DB 저장은 없다."""

    def post(self, request):
        try:
            snapshot = decode_snapshot(request.POST.get('snapshot', ''))
        except InvalidSnapshot as error:
            return self.error(str(error))
        return self.json(snapshot)


class ScopeView(JsonFormView):
    """지역과 종목을 검증한 뒤 그 조건의 시설 후보를 다룬다."""

    form_class = ScopeForm

    def get(self, request):
        return self.submit(request.GET)

    def form_valid(self, form):
        return self.respond(candidates(**form.cleaned_data))

    def respond(self, rows):
        raise NotImplementedError


class FacilityListView(ScopeView):
    def respond(self, rows):
        eligible_count = len(rows)
        query = self.request.GET.get('q', '').strip()[:MAX_QUERY_LENGTH].casefold()
        if query:
            rows = [row for row in rows if query in row.name.casefold() or query in row.address.casefold()]
        page = Paginator(rows, conf.PAGE_SIZE).get_page(self.request.GET.get('page', 1))
        return self.json({'count': len(rows), 'eligible_count': eligible_count, 'page': page.number,
                          'pages': page.paginator.num_pages,
                          'rows': [{'id': row.id, 'token': facility_token(row),
                                    'name': row.name, 'address': row.address,
                                    'type': row.facility_type, 'state': row.state,
                                    'photo': centre_photo(row.id)} for row in page]})


class FacilityDetailView(ScopeView):
    def respond(self, rows):
        row = next((row for row in rows if row.id == self.request.GET.get('id')), None)
        if row is None:
            return self.error('현재 조건에서 시설을 찾을 수 없습니다.', 404)
        return render(self.request, 'dashboard/_plan_detail.html',
                      {'selected': row, 'transit': facility_transit(row)})


class PreviewView(JsonFormView):
    form_class = PlanForm

    def post(self, request):
        return self.submit(request.POST)

    def form_valid(self, form):
        created = timezone.localtime()
        context = report_context(form.cleaned_data, form.selected, form.statistics, created)
        token = self.request.POST.get('ai_review_token', '')
        if token:
            try:
                context['ai_review'] = review_from_token(token, form)
            except (BadSignature, ValueError, KeyError, TypeError):
                return self.error('검토 후 입력이 변경되었거나 검토가 만료되었습니다. AI 검토를 다시 실행하거나 포함 선택을 해제해 주세요.')
        result = render(self.request, 'dashboard/_plan_result.html', context)
        if self.request.headers.get('Accept') != 'application/json':
            return result
        summary = report_summary(form.cleaned_data, form.selected, created)
        html = result.content.decode(result.charset)
        # HTML은 서버 템플릿에서 이스케이프된 결과만 서명한다. 복원 시에는
        # localStorage의 임의 HTML을 신뢰하지 않고 이 서명을 먼저 확인한다.
        return self.json({'html': html, 'summary': summary,
                          'snapshot': encode_snapshot(html, summary)})
