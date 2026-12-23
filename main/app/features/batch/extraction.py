"""원본 CSV 한 개에서 대상 지역의 행만 검증해 준비본으로 쓴다."""
from __future__ import annotations

import codecs
import csv
import hashlib
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from app.common.regions import RegionProfile
from app.common.sources import SourceSpec
from app.framework.utils import FileUtils

from .files import write_log

# 행을 반영하지 않는 이유. 앞의 셋은 manifest의 품질 기록으로 남긴다.
MISSING_CODE = "missing"
INVALID_CODE = "invalid"
MISMATCHED_CODE = "mismatch"
OTHER_REGION = "other_region"


@dataclass(frozen=True)
class ExtractResult:
    source: Path
    output: Path
    source_rows: int
    matched_rows: int
    skipped_rows: int
    missing_region_codes: int
    invalid_region_codes: int
    region_code_mismatches: int
    sha256: str

    @property
    def seoul_rows(self) -> int:
        """기존 출력과 테스트에서 사용하던 서울 행 이름을 유지한다."""
        return self.matched_rows


class _HashingCsvOutput:
    """CSV를 쓰는 동시에 최종 파일의 SHA-256을 계산한다."""

    def __init__(self, output):
        self.output = output
        self.digest = hashlib.sha256()
        self._write_bytes(codecs.BOM_UTF8)

    def _write_bytes(self, value: bytes) -> int:
        self.digest.update(value)
        return self.output.write(value)

    def write(self, value: str) -> int:
        encoded = value.encode("utf-8")
        self._write_bytes(encoded)
        return len(value)

    def hexdigest(self) -> str:
        return self.digest.hexdigest()


def _district_code_issue(province_code: str, district_code: str) -> str | None:
    """원본 전체의 시군구 코드 누락, 형식 오류, 앞자리 불일치를 판정한다."""
    if not district_code:
        return MISSING_CODE
    if not district_code.isdigit():
        return INVALID_CODE
    if province_code.isdigit() and province_code[:2] != district_code[:2]:
        return MISMATCHED_CODE
    return None


def _province_code_issue(province_code: str) -> str | None:
    """대상 지역으로 판정된 행의 시도 코드가 유효한지 확인한다."""
    if not province_code:
        return MISSING_CODE
    if not province_code.isdigit():
        return INVALID_CODE
    return None


@dataclass(frozen=True)
class _RegionColumns:
    """지역 판별에 쓰는 열의 위치."""

    province_code: int
    province_name: int
    district_code: int
    district_name: int

    @property
    def last(self) -> int:
        return max(self.province_code, self.province_name, self.district_code, self.district_name)


def _region_columns(source: Path, header: list[str], spec: SourceSpec) -> _RegionColumns:
    names = (
        spec.province_code_column,
        spec.province_name_column,
        spec.district_code_column,
        spec.district_name_column,
    )
    missing = [name for name in names if name not in header]
    if missing:
        raise ValueError(f"{source.name}에 지역 판별 열이 없습니다: {', '.join(missing)}")
    return _RegionColumns(*(header.index(name) for name in names))


def _row_issue(row: list[str], columns: _RegionColumns, profile: RegionProfile) -> str | None:
    """행을 제외할 이유. 반영할 행이면 None."""
    # 원본 전체의 시군구 코드 품질을 먼저 검사한다.
    if len(row) <= columns.last:
        return MISSING_CODE
    province_code = row[columns.province_code].strip()
    issue = _district_code_issue(province_code, row[columns.district_code].strip())
    if issue:
        return issue
    if not profile.matches(province_code, row[columns.province_name]):
        return OTHER_REGION
    # 이름으로 대상 지역이 확인돼도 시도 코드가 없거나 잘못되면 제외한다.
    return _province_code_issue(province_code)


def extract_to_part(
    source: Path,
    output: Path,
    spec: SourceSpec,
    profile: RegionProfile,
) -> ExtractResult:
    """원본을 순차적으로 읽어 새 최종 파일의 준비본을 생성한다."""
    if not source.is_file():
        raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {source}")

    part = FileUtils.part_path(output)
    source_rows = 0
    matched_rows = 0
    skipped = Counter()

    try:
        with source.open("r", encoding="utf-8-sig", newline="") as input_file:
            reader = csv.reader(input_file)
            header = next(reader, None)
            if not header:
                raise ValueError(f"CSV 헤더가 없습니다: {source.name}")

            columns = _region_columns(source, header, spec)

            with part.open("wb") as raw_output:
                output_file = _HashingCsvOutput(raw_output)
                writer = csv.writer(output_file)
                writer.writerow(header)

                for row in reader:
                    source_rows += 1
                    issue = _row_issue(row, columns, profile)
                    if issue is OTHER_REGION:
                        continue
                    if issue:
                        skipped[issue] += 1
                        continue

                    writer.writerow(row)
                    matched_rows += 1

                raw_output.flush()
                sync_started = perf_counter()
                os.fsync(raw_output.fileno())
                sync_seconds = perf_counter() - sync_started
                output_sha256 = output_file.hexdigest()

        write_log(output.parent, f"BATCH_DIAG 파일 동기화: {source.name} "
                   f"fsync={sync_seconds:.3f}초 pid={os.getpid()}")
        if matched_rows == 0:
            raise ValueError(
                f"{profile.display_name} 행을 한 건도 찾지 못했습니다: {source.name}"
            )

        return ExtractResult(
            source=source,
            output=output,
            source_rows=source_rows,
            matched_rows=matched_rows,
            skipped_rows=skipped.total(),
            missing_region_codes=skipped[MISSING_CODE],
            invalid_region_codes=skipped[INVALID_CODE],
            region_code_mismatches=skipped[MISMATCHED_CODE],
            sha256=output_sha256,
        )
    except Exception:
        part.unlink(missing_ok=True)
        raise
