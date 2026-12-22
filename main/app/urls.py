"""Compose feature routes. Each module owns its controllers."""
from django.urls import include, path

FEATURES = ('batch', 'dashboard', 'planning', 'ai_review', 'programs', 'facilities', 'policies', 'overview')

urlpatterns = [path('', include(f'app.features.{name}.urls')) for name in FEATURES]
