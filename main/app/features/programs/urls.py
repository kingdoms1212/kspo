"""programs routes; public names and paths remain stable."""
from django.urls import path
from . import views

urlpatterns = [
    path('programs', views.ProgramListView.as_view(), name='programs'),
    path('export/programs.xlsx', views.ProgramExportView.as_view(), name='export_programs'),
]
