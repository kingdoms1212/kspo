"""Policy listing controller: dialog fragment or standalone page."""
from app.framework.web.views import ScreenView

from .services import policy_panel


class PolicyListView(ScreenView):
    page = 'policies'
    page_template = 'policies/index.html'
    fragment_template = 'policies/_list.html'

    def get_context(self):
        return policy_panel()
