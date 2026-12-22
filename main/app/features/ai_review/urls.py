"""지역 분석 경로. 화면이 쓰는 주소와 이름은 그대로 유지한다."""
from django.urls import path

from . import views

urlpatterns = [
    path('dashboard/ai/region', views.region_review, name='region_review'),
]
