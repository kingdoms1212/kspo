"""자료의 세대를 확인해 메모리 캐시를 자동으로 갱신한다."""
import logging
import threading

from app.framework.runtime.diagnostics import trace

from .base import DataGenerationPending, DataReader


logger = logging.getLogger(__name__)


class VersionedCache:
    """각 프로세스에서 한 번만 적재하고 세대 변경 시 자동 갱신한다."""

    def __init__(self, reader: DataReader, source, loader):
        self.reader = reader
        self.source = source
        self.loader = loader
        self._lock = threading.Lock()
        self._version = None
        self._arguments = None
        self._value = None
        self._loaded = False
        self.background_refresh = False

    def get(self, *arguments, refresh=False):
        """같은 세대는 재사용하고 새 세대만 안전하게 다시 적재한다."""
        # 웹 서버의 갱신 스레드가 관리할 때는 요청이 자료 읽기/잠금을
        # 부담하지 않는다. 아직 적재되지 않은 경우에는 기존 동작으로 복구한다.
        if self.background_refresh and not refresh and self._loaded and self._arguments == arguments:
            return self._value
        if not self._loaded:
            self._trace('cache.version.begin')
        try:
            version = self.reader.version(self.source)
        except Exception as error:
            return self._keep_previous(arguments, error, '자료 세대 확인 실패로 기존 캐시를 유지합니다: %s')
        if self._is_current(version, arguments):
            return self._value

        self._trace('cache.lock.wait')
        with self._lock:
            self._trace('cache.lock.acquired')
            try:
                version = self.reader.version(self.source)
            except Exception as error:
                return self._keep_previous(arguments, error, '자료 세대 확인 실패로 기존 캐시를 유지합니다: %s')
            if self._is_current(version, arguments):
                return self._value

            try:
                self._trace('cache.load.begin')
                value = self.loader(*arguments)
                self._trace('cache.load.end')
                if self.reader.version(self.source) != version:
                    raise DataGenerationPending(f'자료 적재 중 세대가 변경되었습니다: {self.source}')
            except Exception as error:
                return self._keep_previous(arguments, error, '새 자료 적재 실패로 기존 캐시를 유지합니다: %s')

            # 완전한 적재가 끝난 뒤에만 기존 메모리를 교체한다.
            self._value = value
            self._version = version
            self._arguments = arguments
            self._loaded = True
            self._trace('cache.publish')
            return value

    def _trace(self, event):
        trace(event, filename=self.source, thread=threading.get_ident())

    def _is_current(self, version, arguments):
        return self._loaded and self._version == version and self._arguments == arguments

    def _keep_previous(self, arguments, error, message):
        """이미 읽은 목록이 있으면 그대로 서비스하고, 없으면 원래 오류를 올린다.

        교체 중(DataGenerationPending)은 정상 과정이므로 로그를 남기지 않는다.
        """
        if not self._loaded or self._arguments != arguments:
            raise error
        if not isinstance(error, DataGenerationPending):
            logger.error(message, self.source, exc_info=error)
        return self._value

    def refresh(self, *arguments):
        """현재 세대를 확인하고 메모리가 교체되었는지 반환한다."""
        previous = self._value
        value = self.get(*arguments, refresh=True)
        return value is not previous

    def source_exists(self):
        return self.reader.exists(self.source)

    def set_background_refresh(self, enabled):
        """실행 관리자가 내부 캐시 상태에 접근하지 않고 갱신 방식을 선택한다."""
        self.background_refresh = enabled

    @property
    def is_loaded(self):
        """최초 적재가 끝났는지만 알린다. 세대 갱신 중에도 참을 유지한다.

        준비 상태 판정은 이 값만 본다. 갱신은 옛 메모리를 그대로 서비스하면서
        진행하므로(`get`의 background_refresh 경로), 갱신 중을 미준비로 보면
        멀쩡한 자료를 두고 화면을 막게 된다.
        """
        return self._loaded

    def clear(self):
        """테스트와 수동 점검을 위해 현재 프로세스 캐시만 비운다."""
        with self._lock:
            self._version = None
            self._arguments = None
            self._value = None
            self._loaded = False
