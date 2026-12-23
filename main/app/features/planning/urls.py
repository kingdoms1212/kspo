"""프로그램 설계 경로. 화면이 쓰는 주소와 이름은 그대로 유지한다."""
from django.urls import path

from . import ai_views, views

urlpatterns = [
    path('dashboard/ai/plan', ai_views.PlanReviewView.as_view(), name='plan_review'),
    path('dashboard/plan/facilities', views.FacilityListView.as_view(), name='plan_facilities'),
    path('dashboard/plan/facility', views.FacilityDetailView.as_view(), name='plan_facility_detail'),
    path('dashboard/plan/preview', views.PreviewView.as_view(), name='plan_preview'),
    path('dashboard/plan/restore', views.RestoreView.as_view(), name='plan_restore'),
]
