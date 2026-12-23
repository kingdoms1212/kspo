"""한 프로세스에서 AI 분석을 한 번에 하나만 실행한다. 지역 분석과 계획 검토가 함께 쓴다."""
from contextlib import contextmanager
from threading import BoundedSemaphore

_slot = BoundedSemaphore(1)


@contextmanager
def analysis_slot():
    """차례를 얻었는지 알려 준다. 기다리지 않으므로 False면 호출부가 바로 안내한다."""
    acquired = _slot.acquire(blocking=False)
    try:
        yield acquired
    finally:
        if acquired:
            _slot.release()
