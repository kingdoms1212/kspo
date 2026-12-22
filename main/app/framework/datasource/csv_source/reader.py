"""서비스 CSV를 필요한 열만 읽는다. 업무 규칙은 두지 않는다."""
import csv
from pathlib import Path

from django.conf import settings

from ..base import DataReader, DataReadError
from .generation import source_version

ENCODING = 'utf-8-sig'


class CsvReader(DataReader):
    """settings.DATA_DIR 아래의 CSV 파일. `source`는 파일명이다."""

    def exists(self, source):
        return self._path(source).exists()

    def version(self, source):
        return source_version(source)

    def has_columns(self, source, columns):
        """[SG001] - 시설 현황 데이터 예외처리 보완
        자료 파일에 기대한 열이 모두 있는지 확인한다.

        `rows`는 열이 없으면 아무 행도 내보내지 않고 조용히 끝난다. 그
        상태는 '이 시설에 자료가 없다'와 구분되지 않아, 원본 열 이름이 바뀌면 모든
        시설이 '정보 없음'으로 보인다. 읽기 전에 따로 확인해 두 경우를 가른다.
        """
        if not self.exists(source):
            return False
        try:
            with self._open(source) as file:
                headers = next(csv.reader(file), [])
        except (OSError, UnicodeError, csv.Error):
            return False
        return set(columns).issubset(headers)

    def rows(self, source, columns):
        """Stream only the requested columns, skipping rows whose width is wrong.

        Values are interned so the large usage ledger shares its repeated region,
        facility and sport strings instead of holding one object per row.
        """
        if not self.exists(source):
            return
        pool = {}
        try:
            with self._open(source) as file:
                reader = csv.reader(file)
                headers = next(reader, [])
                if not set(columns).issubset(headers):
                    return
                index = [headers.index(column) for column in columns]
                width = len(headers)
                for values in reader:
                    if len(values) != width:
                        continue
                    yield tuple(pool.setdefault(v, v) for v in (values[i].strip() for i in index))
        except (UnicodeError, csv.Error) as error:
            raise DataReadError(f'CSV를 해석할 수 없습니다: {source}: {error}') from error

    @staticmethod
    def _path(source):
        return Path(settings.DATA_DIR) / source

    def _open(self, source):
        return self._path(source).open('r', encoding=ENCODING, newline='')
