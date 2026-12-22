"""CSV 저장소의 베이스 클래스. 새 자료는 상속해서 파일, 열, 해석 방법만 정한다."""
from abc import ABC, abstractmethod

from app.framework.runtime.targets import CsvWarmupTarget

from .reader import columns_present, data_path, read_columns
from .versioned_csv import VersionedCsvCache


class CsvRepository(ABC):
    """CSV 하나를 읽어 세대가 바뀔 때까지 메모리에 둔다."""

    filename: str
    columns: tuple[str, ...]
    # 사전 적재할 저장소만 정한다. 준비 조건과 안내 화면이 이 이름을 쓴다.
    key = ''
    label = ''

    def __init__(self):
        self._cache = VersionedCsvCache(self.filename, self.load)

    @abstractmethod
    def load(self, *arguments):
        """CSV를 처음부터 읽어 메모리에 둘 결과를 만든다."""

    def get(self, *arguments):
        """같은 세대와 인자에서는 다시 읽지 않는다."""
        return self._cache.get(*arguments)

    def clear(self):
        self._cache.clear()

    def read_rows(self):
        """필요한 열만 `columns` 순서의 튜플로 한 행씩 읽는다."""
        return read_columns(self.filename, self.columns)

    def file_exists(self):
        return data_path(self.filename).exists()

    def has_columns(self):
        return columns_present(self.filename, self.columns)

    def warmup_target(self):
        if not self.key:
            raise ValueError(f'{type(self).__name__}에 사전 적재 이름(key)이 없습니다.')
        return CsvWarmupTarget.from_cache(self.key, self.label, self._cache)


class CsvListRepository(CsvRepository):
    """목록과 건수 보고를 함께 만드는 저장소. `load`는 `(목록, 보고)`를 돌려준다."""

    def rows(self):
        return self.get()[0]

    def report(self):
        return self.get()[1]
