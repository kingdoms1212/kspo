"""facilities routes; public names and paths remain stable."""
from django.urls import path
from . import views

urlpatterns = [
    path('facilities', views.FacilityListView.as_view(), name='facilities'),
    path('export/facilities.xlsx', views.FacilityExportView.as_view(), name='export_facilities'),
    path('export/facility-transit.xlsx', views.FacilityTransitExportView.as_view(), name='export_facility_transit'),
]
