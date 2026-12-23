from django.apps import AppConfig as DjangoAppConfig


class AppConfig(DjangoAppConfig):
    name = 'app'

    def ready(self):
        """잘못된 설정은 첫 요청이 아니라 기동할 때 드러낸다."""
        from app.framework.config import conf
        conf.load()
