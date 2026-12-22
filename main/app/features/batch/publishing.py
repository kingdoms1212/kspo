"""준비본을 서비스 파일로 교체하고 새 세대를 manifest로 공개한다."""
from __future__ import annotations

import codecs
import json
import os
from pathlib import Path

from app.common.regions import RegionProfile
from app.common.sources import SourceSpec
from app.framework.datasource.csv_source.manifest import MANIFEST_FILE
from app.framework.utils import DateUtils, FileUtils

from .extraction import ExtractResult


def _legacy_temp_path(output_dir: Path, spec: SourceSpec, profile: RegionProfile) -> Path:
    """이전 배치 버전이 남긴 temp 백업 경로를 반환한다."""
    return output_dir / f"{Path(spec.filename).stem}_{profile.output_suffix}_temp.csv"


def read_source_version(data_dir: Path, specs: tuple[SourceSpec, ...]) -> dict:
    """빠른 변경 감지를 위해 배포 버전과 원본 파일 정보를 수집한다."""
    render_commit = os.environ.get("RENDER_GIT_COMMIT", "").strip()
    files = {}
    for spec in specs:
        source = data_dir / spec.filename
        if not source.is_file():
            raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {source}")
        stat = source.stat()
        details = {"size": stat.st_size}
        # 로컬에서는 파일 수정 시각으로 변경을 감지하고 Render에서는 배포 SHA를 사용한다.
        if not render_commit:
            details["mtime_ns"] = stat.st_mtime_ns
        files[spec.filename] = details
    return {"render_git_commit": render_commit, "files": files}


def current_generation_if_unchanged(
    output_dir: Path,
    specs: tuple[SourceSpec, ...],
    profile: RegionProfile,
    source_version: dict,
) -> str | None:
    """원본과 운영 파일이 그대로면 현재 세대를 반환한다."""
    try:
        manifest = FileUtils.read_json(output_dir / MANIFEST_FILE)
        if manifest.get("source_version") != source_version:
            return None
        if manifest.get("region", {}).get("key") != profile.key:
            return None
        published = manifest.get("files", {})
        for spec in specs:
            filename = spec.final_filename_for(profile)
            details = published.get(filename, {})
            path = output_dir / filename
            if (
                not path.is_file()
                or not details.get("rows")
                or path.stat().st_size != details.get("size")
            ):
                return None
        generation = manifest.get("generation")
        return str(generation) if generation else None
    except (FileNotFoundError, OSError, json.JSONDecodeError, AttributeError, TypeError):
        return None


def publish_prepared_files(
    output_dir: Path,
    specs: tuple[SourceSpec, ...],
    profile: RegionProfile,
) -> list[Path]:
    """추출 중 검증을 마친 준비본을 최종 파일로 반영한다."""
    finals = [output_dir / spec.final_filename_for(profile) for spec in specs]
    files = [(FileUtils.part_path(final), final) for final in finals]

    # 모든 준비본이 비어 있지 않아야 기존 서비스 파일을 변경한다.
    for part, _ in files:
        if not part.is_file() or part.stat().st_size <= len(codecs.BOM_UTF8):
            raise ValueError(f"새 지역 CSV 준비본이 없거나 비어 있습니다: {part.name}")

    # os.replace를 사용해 개별 운영 파일이 불완전한 상태로 노출되지 않게 한다.
    for part, final in files:
        os.replace(part, final)

    # 이전 버전에서 만든 백업이 남아 있으면 성공한 교체 뒤 정리한다.
    for spec in specs:
        _legacy_temp_path(output_dir, spec, profile).unlink(missing_ok=True)
    return finals


def publish_manifest(
    output_dir: Path,
    results: list[ExtractResult],
    profile: RegionProfile,
    source_version: dict,
) -> str:
    """네 파일 교체가 끝난 뒤 새 배치 세대를 원자적으로 공개한다."""
    generation = _next_generation(output_dir)
    manifest = {
        "generation": generation,
        "created_at": DateUtils.local_now_text(),
        "region": {
            "key": profile.key,
            "display_name": profile.display_name,
            "output_suffix": profile.output_suffix,
        },
        "source_version": source_version,
        "files": {},
    }
    for result in results:
        stat = result.output.stat()
        manifest["files"][result.output.name] = {
            "mtime_ns": stat.st_mtime_ns,
            "size": stat.st_size,
            "sha256": result.sha256,
            "rows": result.matched_rows,
            "source_rows": result.source_rows,
            "source_quality": {
                "skipped_rows": result.skipped_rows,
                "missing_region_codes": result.missing_region_codes,
                "invalid_region_codes": result.invalid_region_codes,
                "region_code_mismatches": result.region_code_mismatches,
            },
        }

    FileUtils.write_json_atomic(output_dir / MANIFEST_FILE, manifest)
    return generation


def _next_generation(output_dir: Path) -> str:
    """같은 날짜의 배치 실행 횟수를 세대 번호로 만든다."""
    today = DateUtils.local_today_text()
    count = 0
    try:
        previous = str(FileUtils.read_json(output_dir / MANIFEST_FILE).get("generation", ""))
        prefix, separator, sequence = previous.rpartition("_")
        if separator and prefix == today and sequence.isdigit():
            count = int(sequence) + 1
    except (FileNotFoundError, OSError, json.JSONDecodeError, AttributeError):
        pass
    return f"{today}_{count}"
