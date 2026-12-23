"""설정 파일 변경을 감지해 재시작 없이 새 값을 돌려준다.

값은 사용할 때마다 `conf.이름`으로 읽는다. 모듈 상수에 담아 두면 변경이 반영되지
않는다. Django settings에 같은 이름이 있으면 그 값을 쓴다. 재시작이 필요한 항목은
settings.py가 고정하고, 테스트는 `override_settings`로 값을 바꾼다.
"""
import logging
import threading
from pathlib import Path
from time import monotonic

from django.conf import settings
from django.utils.module_loading import import_string

from app.framework.utils import FileUtils

from .fields import ConfigError, load_values

logger = logging.getLogger(__name__)
CHECK_INTERVAL_SECONDS = 1.0
_UNSET = object()


class RuntimeConfig:
    def __init__(self, path=None, fields=None, check_interval=CHECK_INTERVAL_SECONDS):
        """인자가 없으면 settings.APP_CONFIG_FILE과 APP_CONFIG_SCHEMA를 처음 쓸 때 읽는다."""
        self._path = path
        self._fields = fields
        self._check_interval = check_interval
        self._lock = threading.Lock()
        self._listeners = {}
        self._values = None
        self._signature = None
        self._checked_at = 0.0

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        values = self._current()
        if name not in values:
            raise AttributeError(f'정의되지 않은 설정입니다: {name}')
        override = getattr(settings, name, _UNSET)
        return values[name] if override is _UNSET else override

    def load(self):
        """기동할 때 한 번 호출해 잘못된 설정을 바로 드러낸다."""
        self._current()

    def subscribe(self, name, callback):
        """`name` 값이 바뀌면 `callback(새 값)`을 호출한다. 같은 함수는 한 번만 등록된다."""
        with self._lock:
            self._listeners.setdefault(name, set()).add(callback)

    def _current(self):
        if self._values is not None and monotonic() - self._checked_at < self._check_interval:
            return self._values
        changes = []
        with self._lock:
            if self._values is None:
                self._initialize()
            elif monotonic() - self._checked_at >= self._check_interval:
                changes = self._reload_if_changed()
            values = self._values
        for callback, value in changes:
            try:
                callback(value)
            except Exception:
                logger.exception('설정 변경을 적용하지 못했습니다.')
        return values

    def _initialize(self):
        if self._path is None:
            self._path = settings.APP_CONFIG_FILE
        if self._fields is None:
            self._fields = import_string(settings.APP_CONFIG_SCHEMA)
        self._signature = self._file_signature()
        self._values = load_values(self._path, self._fields)
        self._checked_at = monotonic()

    def _file_signature(self):
        try:
            return FileUtils.signature(self._path)
        except OSError:
            return None

    def _reload_if_changed(self):
        """잘못 고친 파일은 기록만 하고 직전 값을 유지한다. 서비스는 멈추지 않는다."""
        self._checked_at = monotonic()
        signature = self._file_signature()
        # 편집기가 파일을 교체하는 순간에는 잠시 없을 수 있어 다음 확인을 기다린다.
        if signature is None or signature == self._signature:
            return []
        self._signature = signature
        try:
            values = load_values(self._path, self._fields)
        except (ConfigError, OSError) as error:
            logger.error('설정 변경을 무시하고 기존 값을 유지합니다: %s', error)
            return []
        changed = [name for name, value in values.items() if value != self._values[name]]
        self._values = values
        if changed:
            logger.info('설정을 다시 읽었습니다: %s 변경=%s', Path(self._path).name, ','.join(changed))
        return [(callback, values[name]) for name in changed
                for callback in tuple(self._listeners.get(name, ()))]
