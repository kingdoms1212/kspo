"""Transient program plans. No database, session or filesystem persistence."""
from django import forms
from django.core import signing

from app.features.usage.services import dashboard_data, selected_districts

from .matching import SPORT_TYPES, candidates, facility_from_token

# 화면(static/program-planner.js)도 같은 한도를 안내하므로 함께 바꾼다.
MAX_FACILITIES = 20
MAX_CAPACITY = 100_000
MAX_FEE = 100_000_000
FEE_UNITS = ('월', '회', '과정')


class ScopeForm(forms.Form):
    region = forms.CharField(max_length=30)
    district = forms.CharField(required=False, max_length=300)
    sport = forms.ChoiceField(choices=[(name, name) for name in SPORT_TYPES])

    def clean(self):
        cleaned = super().clean()
        region = cleaned.get('region', '')
        district = cleaned.get('district', '')
        self.statistics = dashboard_data(region, district)
        if region not in self.statistics['region_options']:
            self.add_error('region', '지도에서 조회할 시·도를 선택해 주세요.')
        elif any(name not in self.statistics['region_district_options'].get(region, [])
                 for name in selected_districts(district)):
            self.add_error('district', '선택 지역에 속하는 시·군·구를 다시 선택해 주세요.')
        return cleaned


class PlanForm(ScopeForm):
    ai_review = forms.BooleanField(required=False)
    without_facility = forms.BooleanField(required=False)
    target = forms.CharField(required=False, max_length=100)
    start = forms.DateField(required=False)
    end = forms.DateField(required=False)
    name = forms.CharField(max_length=100)
    capacity = forms.IntegerField(min_value=1, max_value=MAX_CAPACITY)
    description = forms.CharField(max_length=2000)
    fee = forms.IntegerField(min_value=0, max_value=MAX_FEE)
    fee_unit = forms.ChoiceField(choices=[(unit, unit) for unit in FEE_UNITS])

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('start') and cleaned.get('end') and cleaned['start'] > cleaned['end']:
            self.add_error('end', '종료일은 시작일보다 빠를 수 없습니다.')
        tokens = self.data.getlist('facilities')
        if (not tokens and not cleaned.get('without_facility')) or len(tokens) > MAX_FACILITIES or len(tokens) != len(set(tokens)):
            self.add_error(None, f'시설은 중복 없이 1~{MAX_FACILITIES}곳 선택해 주세요.')
            return cleaned
        if any(field not in cleaned for field in ('region', 'sport', 'district')):
            return cleaned
        eligible = {row.id: row for row in candidates(cleaned['region'], cleaned['district'], cleaned['sport'])}
        self.selected = []
        # [SH260917] 동의와 실제 후보 부재를 모두 검증하여 시설 미정 계획을 허용합니다.
        if not tokens:
            if eligible:
                self.add_error(None, '매칭되는 후보 시설이 있습니다. 시설을 선택해 주세요.')
            return cleaned
        try:
            for token in tokens:
                self.selected.append(facility_from_token(token, eligible))
        except (signing.BadSignature, ValueError, TypeError, IndexError):
            self.add_error(None, '지역·종목·시설 자료가 변경되었거나 선택이 만료되었습니다. 시설을 다시 선택해 주세요.')
        return cleaned
