"""실행 중에 바뀌는 설정. 사용하는 쪽은 `from app.framework.config import conf`."""
from .runtime import RuntimeConfig

conf = RuntimeConfig()

__all__ = ['RuntimeConfig', 'conf']
