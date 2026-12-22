"""화면, 엑셀, JSON 요청의 베이스 뷰. 기능은 상속해서 자기 내용만 채운다."""
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from .exports import excel_response, over_export_limit
from .partials import render_screen


class ScreenView(View):
    """전체 화면을 보여 주고, htmx 요청이면 바뀌는 부분만 돌려준다."""

    page = ''
    page_template = ''
    # 비워 두면 언제나 전체 화면을 돌려준다.
    fragment_template = ''

    def get(self, request):
        return self.render_screen({'page': self.page, **self.get_context()})

    def get_context(self):
        return {}

    def render_screen(self, context):
        if not self.fragment_template:
            return render(self.request, self.page_template, context)
        return render_screen(self.request, self.page_template, self.fragment_template, context)


class ExcelExportView(View):
    """조회 결과를 엑셀로 내려준다. 건수가 한도를 넘으면 자르지 않고 거절한다."""

    filename = ''
    headers = ()

    def get(self, request):
        rows = self.get_rows()
        refusal = over_export_limit(len(rows))
        if refusal is not None:
            return refusal
        return excel_response(self.filename, self.headers, map(self.row_values, rows))

    def get_rows(self):
        raise NotImplementedError

    def row_values(self, row):
        """`headers`와 같은 순서의 값."""
        raise NotImplementedError


@method_decorator(never_cache, name='dispatch')
class NoStoreView(View):
    """요청마다 새로 계산하며 브라우저가 보관하면 안 되는 응답."""

    # HEAD와 OPTIONS는 받지 않는다. 메서드를 정의한 요청만 처리한다.
    http_method_names = ['get', 'post']

    def json(self, data, status=200):
        return JsonResponse(data, status=status)

    def error(self, message, status=400):
        return self.json({'error': message}, status)


class JsonFormView(NoStoreView):
    """입력을 폼으로 검증하고, 틀리면 항목별 오류를 400으로 돌려준다."""

    form_class = None

    def submit(self, data):
        form = self.form_class(data)
        rejection = self.reject_invalid(form)
        return self.form_valid(form) if rejection is None else rejection

    def reject_invalid(self, form):
        """입력이 틀리면 오류 응답을, 맞으면 None을 돌려준다."""
        return None if form.is_valid() else self.json({'errors': form.errors}, 400)

    def form_valid(self, form):
        raise NotImplementedError
