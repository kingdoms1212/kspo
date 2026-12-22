"""베이스 뷰를 상속한 화면이 얻는 동작."""
import json

from django import forms
from django.test import RequestFactory, SimpleTestCase, override_settings

from .views import ExcelExportView, JsonFormView, NoStoreView


class SampleExport(ExcelExportView):
    filename = 'sample.xlsx'
    headers = ('이름',)

    def get_rows(self):
        return ['가', '나']

    def row_values(self, row):
        return [row]


class SampleForm(forms.Form):
    name = forms.CharField()


class SampleJson(JsonFormView):
    form_class = SampleForm

    def post(self, request):
        return self.submit(request.POST)

    def form_valid(self, form):
        return self.json(form.cleaned_data)


class BaseViewTests(SimpleTestCase):
    def setUp(self):
        self.request = RequestFactory()

    def test_export_writes_rows_and_refuses_above_the_limit(self):
        response = SampleExport.as_view()(self.request.get('/'))
        self.assertIn('sample.xlsx', response['Content-Disposition'])
        with override_settings(EXPORT_ROW_LIMIT=1):
            self.assertEqual(SampleExport.as_view()(self.request.get('/')).status_code, 400)

    def test_form_view_returns_field_errors_or_the_result(self):
        view = SampleJson.as_view()
        invalid = view(self.request.post('/', {}))
        self.assertEqual(invalid.status_code, 400)
        self.assertIn('name', json.loads(invalid.content)['errors'])
        valid = view(self.request.post('/', {'name': 'a'}))
        self.assertEqual(json.loads(valid.content), {'name': 'a'})

    def test_no_store_view_accepts_only_defined_methods(self):
        class Read(NoStoreView):
            def get(self, request):
                return self.json({})
        view = Read.as_view()
        self.assertIn('no-store', view(self.request.get('/'))['Cache-Control'])
        for method in ('post', 'head', 'options'):
            response = view(getattr(self.request, method)('/'))
            self.assertEqual(response.status_code, 405)
            self.assertIn('no-store', response['Cache-Control'])
