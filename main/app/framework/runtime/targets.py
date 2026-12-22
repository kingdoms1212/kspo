"""사전 적재 대상과 화면별 준비 조건의 형식. 실제 내용은 settings가 가리키는 조립 모듈에 있다."""
from collections.abc import Callable
from dataclasses import dataclass

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class WarmupTarget:
    key: str
    label: str
    source: str
    refresh: Callable[[], bool]
    set_background_refresh: Callable[[bool], None]
    is_ready: Callable[[], bool]
    source_exists: Callable[[], bool]

    @classmethod
    def from_cache(cls, key, label, cache):
        """저장소가 캐시를 공개하지 않고 실행 관리에 필요한 동작만 넘긴다."""
        return cls(key, label, cache.source, cache.refresh,
                   cache.set_background_refresh, lambda: cache.is_loaded,
                   cache.source_exists)


@dataclass(frozen=True)
class ReadinessPolicy:
    routes: tuple[tuple[str, tuple[str, ...]], ...]
    exempt_prefixes: tuple[str, ...]
    json_prefixes: tuple[str, ...]

    def required_targets(self, path):
        """이 경로가 필요한 목록 키. 해당 없으면 None."""
        for prefix, keys in self.routes:
            if path == prefix or path.startswith((prefix + '/', prefix + '.')):
                return keys
        return None

    def is_exempt(self, path):
        return path.startswith(self.exempt_prefixes)

    def expects_json(self, path):
        return path.startswith(self.json_prefixes)


def csv_warmup_targets():
    return import_string(settings.CSV_WARMUP_TARGETS)()


def readiness_policy():
    return import_string(settings.READINESS_POLICY)
