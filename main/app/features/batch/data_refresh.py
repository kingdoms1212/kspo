"""설정에 따라 지역 데이터의 반영 대상을 선택한다."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from app.common.regions import RegionProfile
from app.common.sources import SOURCE_SPECS, SourceSpec
from app.framework.config import conf

from .files import DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR
from .regional_csv_batch import refresh_region_csvs


CSV_MODE = "csv"
DB_MODE = "db"


class RegionStorage(ABC):
    """정제한 지역 데이터를 반영하는 방식. 새 저장소는 상속해서 STORAGES에 등록한다."""

    @abstractmethod
    def refresh(self, profile: RegionProfile, **options):
        """원본을 정제해 저장소에 반영한다."""


class CsvStorage(RegionStorage):
    """검증이 끝난 준비본으로 서비스 CSV를 교체한다."""

    def refresh(self, profile: RegionProfile, **options):
        return refresh_region_csvs(profile, **options)


class DbStorage(RegionStorage):
    """DB 모델이 확정되면 BATCH_DB_WRITER에 등록할 저장 함수에 맡긴다."""

    def refresh(self, profile: RegionProfile, **options):
        return self._writer()(profile=profile, **options)

    def _writer(self) -> Callable:
        writer_path = str(conf.BATCH_DB_WRITER).strip()
        if not writer_path:
            raise ImproperlyConfigured(
                "DB 방식에는 BATCH_DB_WRITER 설정이 필요합니다. "
                "DB 모델과 저장기가 준비될 때까지 BATCH_STORAGE_MODE을 csv로 유지하세요."
            )
        writer = import_string(writer_path)
        if not callable(writer):
            raise ImproperlyConfigured("BATCH_DB_WRITER는 호출 가능한 함수여야 합니다.")
        return writer


STORAGES: dict[str, type[RegionStorage]] = {CSV_MODE: CsvStorage, DB_MODE: DbStorage}


def get_storage_mode() -> str:
    """설정된 데이터 반영 방식을 검증해 반환한다."""
    mode = str(conf.BATCH_STORAGE_MODE).strip().lower()
    if mode not in STORAGES:
        choices = ", ".join(sorted(STORAGES))
        raise ImproperlyConfigured(
            f"BATCH_STORAGE_MODE은 {choices} 중 하나여야 합니다: {mode}"
        )
    return mode


def refresh_region_data(
    profile: RegionProfile,
    data_dir: Path = DEFAULT_DATA_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    specs: tuple[SourceSpec, ...] = SOURCE_SPECS,
    progress_callback: Callable[[int, str], None] | None = None,
    force_refresh: bool = False,
):
    """정제 규칙은 유지하고 설정에 맞는 저장 방식으로 지역 데이터를 반영한다.

    CSV 방식은 현재의 안전한 파일 교체 로직을 사용한다. DB 방식은 추후 DB
    모델이 확정되면 ``BATCH_DB_WRITER``에 등록한 저장기로 같은 인자를 전달한다.
    따라서 예약 실행과 수동 실행 코드는 저장 방식이 바뀌어도 수정하지 않는다.
    """
    return STORAGES[get_storage_mode()]().refresh(
        profile,
        data_dir=Path(data_dir),
        output_dir=Path(output_dir),
        specs=specs,
        progress_callback=progress_callback,
        # 수동 실행은 True, 기동·예약 실행은 기본값 False로 동작한다.
        force_refresh=force_refresh,
    )
