"""자료 원본의 계약. 저장소와 캐시는 이 형식만 알고 CSV인지 DB인지는 모른다."""
from abc import ABC, abstractmethod

from django.conf import settings
from django.utils.module_loading import import_string


class DataGenerationPending(RuntimeError):
    """자료 교체와 발행 기록 사이의 짧은 중간 상태를 나타낸다."""


class DataReadError(OSError):
    """원본은 있지만 내용을 해석할 수 없다. 읽기 실패와 함께 OSError로 처리된다."""


class DataReader(ABC):
    """자료 원본 하나의 읽기 모듈. `source`는 파일명이나 테이블명 같은 자료 이름이다."""

    @abstractmethod
    def exists(self, source) -> bool:
        """원본이 준비되어 있는지."""

    @abstractmethod
    def has_columns(self, source, columns) -> bool:
        """기대한 열이 모두 있는지. 읽을 수 없으면 거짓이다."""

    @abstractmethod
    def rows(self, source, columns):
        """`columns` 순서의 문자열 튜플을 한 행씩 내보낸다. 원본이나 열이 없으면 비어 있다."""

    @abstractmethod
    def version(self, source) -> tuple:
        """내용이 바뀌면 달라지는 값. 교체 중이면 DataGenerationPending을 올린다."""


def get_data_reader() -> DataReader:
    """settings.DATA_READER가 가리키는 기본 읽기 모듈."""
    return import_string(settings.DATA_READER)()
