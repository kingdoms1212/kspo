"""Configuration and lazy provider selection. SDK imports stay inside adapters."""
import os
from dataclasses import dataclass
from importlib import import_module

from app.framework.config import conf

from .contracts import AIProvider
from .errors import ReviewError

LIVE_MODE = 'live'
DUMMY_MODE = 'dummy'
DEFAULT_PROVIDER = 'gemini'

# Register a provider module and its dedicated secret environment variable here.
PROVIDERS = {
    'gemini': ('app.features.ai_review.providers.gemini', 'GeminiProvider', 'GEMINI_API_KEY'),
}


@dataclass(frozen=True)
class AIConfig:
    mode: str
    provider: str
    model: str
    timeout: float
    retries: int

    @property
    def key_configured(self):
        spec = PROVIDERS.get(self.provider)
        name = spec[2] if spec else None
        return bool(name and os.environ.get(name, '').strip())


def get_config():
    """요청할 때마다 읽어 설정 파일의 변경을 바로 반영한다."""
    # 이전 설정의 'gemini'는 실제 호출을 뜻한다.
    mode = conf.AI_MODE or (LIVE_MODE if conf.AI_REVIEW_MODE == 'gemini' else conf.AI_REVIEW_MODE)
    provider = conf.AI_PROVIDER or DEFAULT_PROVIDER
    model = conf.AI_MODEL or (conf.GEMINI_MODEL if provider == 'gemini' else '')
    timeout = conf.AI_TIMEOUT_SECONDS
    if timeout is None:
        timeout = conf.GEMINI_TIMEOUT_SECONDS
    return AIConfig(mode, provider, model, timeout, conf.AI_MAX_RETRIES)


def create_provider(config=None) -> AIProvider:
    config = config or get_config()
    if config.mode == DUMMY_MODE:
        from .providers.dummy import DummyProvider
        return DummyProvider()
    if config.mode != LIVE_MODE:
        raise ReviewError('invalid_mode')
    spec = PROVIDERS.get(config.provider)
    if spec is None:
        raise ReviewError('unsupported_provider')
    if not config.model:
        raise ReviewError('invalid_model')
    # [SG003] AI기능 연동 시 예외처리 보완 — 선택된 SDK만 로딩하고 누락을 안전하게 처리합니다.
    if not config.key_configured:
        raise ReviewError('missing_key')
    try:
        provider_class = getattr(import_module(spec[0]), spec[1])
    except ImportError:
        raise ReviewError('sdk_unavailable') from None
    return provider_class(config)
