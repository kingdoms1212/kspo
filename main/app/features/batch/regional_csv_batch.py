"""원본 CSV 네 개를 설정된 지역의 서비스 CSV로 갱신한다.

새 데이터는 먼저 ``.part`` 파일로 완성한다. 모든 파일의 생성과 검증이
끝나면 준비된 파일을 서비스용 최종 파일로 바로 반영하며, 직전 파일을
별도의 ``*_temp.csv``로 보관하지 않는다.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path
from time import perf_counter, thread_time

# 파일을 직접 실행해도 app 패키지를 찾게 한다.
MAIN_ROOT = Path(__file__).resolve().parents[3]
if str(MAIN_ROOT) not in sys.path:
    sys.path.insert(0, str(MAIN_ROOT))

from app.common.regions import REGION_PROFILES, RegionProfile, get_region_profile
from app.common.sources import DEFAULT_REGION_PROFILE, SOURCE_SPECS, SourceSpec
from app.features.batch.extraction import ExtractResult, extract_to_part
from app.features.batch.files import (
    DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR, batch_lock, write_log,
)
from app.features.batch.publishing import (
    current_generation_if_unchanged, publish_manifest, publish_prepared_files, read_source_version,
)
from app.framework.utils import DateUtils, FileUtils

# 화면에 보이는 진행률. 추출이 대부분의 시간을 쓰므로 가장 넓은 구간을 준다.
PROGRESS_CHECKING = 5
PROGRESS_EXTRACT_START = 10
PROGRESS_EXTRACT_SPAN = 60
PROGRESS_VERIFYING = 75
PROGRESS_REPLACED = 90
PROGRESS_DONE = 100
MIN_ELAPSED = 0.000001


def _notify_progress(
    callback: Callable[[int, str], None] | None,
    percent: int,
    message: str,
) -> None:
    """화면 진행률 기록 실패가 운영 CSV 교체를 막지 않게 전달한다."""
    if callback is None:
        return
    try:
        callback(percent, message)
    except Exception:
        pass


def refresh_region_csvs(
    profile: RegionProfile = DEFAULT_REGION_PROFILE,
    data_dir: Path = DEFAULT_DATA_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    specs: tuple[SourceSpec, ...] = SOURCE_SPECS,
    progress_callback: Callable[[int, str], None] | None = None,
    force_refresh: bool = False,
) -> list[ExtractResult]:
    """선택 지역 CSV를 만들며 필요하면 원본 변경 여부와 무관하게 재정제한다."""
    data_dir = Path(data_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[ExtractResult] = []
    started_at = perf_counter()

    with batch_lock(output_dir):
        write_log(output_dir, f"{profile.display_name} CSV 배치를 시작합니다.")
        write_log(output_dir, f"BATCH_DIAG 실행 환경: pid={os.getpid()} "
                   f"ppid={os.getppid()} mode={'forced' if force_refresh else 'normal'} "
                   f"progress_callback={progress_callback is not None} "
                   f"python={sys.version.split()[0]} cpu_count={os.cpu_count()} "
                   f"source={data_dir.resolve()} output={output_dir.resolve()}")
        _notify_progress(progress_callback, PROGRESS_CHECKING, "원본 CSV 확인 중")
        try:
            source_version = read_source_version(data_dir, specs)
            current_generation = None
            if not force_refresh:
                current_generation = current_generation_if_unchanged(
                    output_dir, specs, profile, source_version
                )
            if current_generation:
                write_log(
                    output_dir,
                    f"원본 CSV 변경이 없어 기존 세대를 유지합니다. "
                    f"세대={current_generation}",
                )
                write_log(
                    output_dir,
                    f"{profile.display_name} CSV 변경 확인 소요 시간: "
                    f"{DateUtils.format_elapsed(perf_counter() - started_at)}.",
                )
                _notify_progress(progress_callback, PROGRESS_DONE, "원본 변경 없음")
                return results
            if force_refresh:
                write_log(
                    output_dir,
                    "강제 최신화 요청으로 원본 변경 여부와 관계없이 다시 정제합니다.",
                )

            total_files = len(specs)
            for index, spec in enumerate(specs, start=1):
                file_started_at = perf_counter()
                file_cpu_started = thread_time()
                final = output_dir / spec.final_filename_for(profile)
                result = extract_to_part(
                    data_dir / spec.filename, final, spec, profile
                )
                results.append(result)
                file_wall = perf_counter() - file_started_at
                file_cpu = thread_time() - file_cpu_started
                write_log(output_dir, f"BATCH_DIAG 추출 성능: {spec.filename} "
                           f"wall={file_wall:.3f}초 thread_cpu={file_cpu:.3f}초 "
                           f"cpu_wall_ratio={file_cpu / max(file_wall, MIN_ELAPSED):.3f} "
                           f"rows_per_second={result.source_rows / max(file_wall, MIN_ELAPSED):.0f} "
                           f"source_bytes={result.source.stat().st_size} pid={os.getpid()}")
                write_log(
                    output_dir,
                    f"{spec.filename} 추출 소요 시간: "
                    f"{DateUtils.format_elapsed(perf_counter() - file_started_at)} "
                    f"(원본 {result.source_rows:,}행, 반영 {result.matched_rows:,}행).",
                )
                percent = PROGRESS_EXTRACT_START + round(index / total_files * PROGRESS_EXTRACT_SPAN)
                _notify_progress(
                    progress_callback,
                    percent,
                    f"{Path(spec.filename).stem} 추출 완료",
                )
            _notify_progress(progress_callback, PROGRESS_VERIFYING, "새 CSV 확인 중")
            publish_started_at = perf_counter()
            publish_prepared_files(output_dir, specs, profile)
            write_log(
                output_dir,
                f"운영 CSV 교체 소요 시간: "
                f"{DateUtils.format_elapsed(perf_counter() - publish_started_at)}.",
            )
            _notify_progress(progress_callback, PROGRESS_REPLACED, "운영 CSV 교체 완료")
            manifest_started_at = perf_counter()
            generation = publish_manifest(
                output_dir, results, profile, source_version
            )
            write_log(
                output_dir,
                f"Manifest 생성 소요 시간: "
                f"{DateUtils.format_elapsed(perf_counter() - manifest_started_at)}.",
            )
            write_log(
                output_dir,
                f"{profile.display_name} CSV 배치를 완료했습니다. 세대={generation}",
            )
            write_log(
                output_dir,
                f"{profile.display_name} CSV 배치 소요 시간: "
                f"{DateUtils.format_elapsed(perf_counter() - started_at)}.",
            )
            _notify_progress(progress_callback, PROGRESS_DONE, "배치 완료")
        except Exception as error:
            for spec in specs:
                FileUtils.part_path(
                    output_dir / spec.final_filename_for(profile)
                ).unlink(missing_ok=True)
            write_log(
                output_dir,
                f"{profile.display_name} CSV 배치가 실패했습니다. 오류={error}",
            )
            write_log(
                output_dir,
                f"{profile.display_name} CSV 배치 실패까지 소요 시간: "
                f"{DateUtils.format_elapsed(perf_counter() - started_at)}.",
            )
            raise

    return results


def refresh_seoul_csvs(
    data_dir: Path = DEFAULT_DATA_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    specs: tuple[SourceSpec, ...] = SOURCE_SPECS,
    force_refresh: bool = False,
) -> list[ExtractResult]:
    """기존 호출부에서 서울 프로필 배치를 실행한다."""
    return refresh_region_csvs(
        DEFAULT_REGION_PROFILE,
        data_dir,
        output_dir,
        specs,
        force_refresh=force_refresh,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="원본 CSV 네 개에서 선택 지역 행을 추출해 서비스 CSV를 갱신합니다."
    )
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--region",
        choices=sorted(REGION_PROFILES),
        default=DEFAULT_REGION_PROFILE.key,
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="원본 CSV가 변경되지 않았어도 서비스 CSV를 다시 정제합니다.",
    )
    args = parser.parse_args()

    profile = get_region_profile(args.region)
    results = refresh_region_csvs(
        profile,
        args.data_dir,
        args.output_dir,
        force_refresh=args.force_refresh,
    )
    for result in results:
        print(
            f"{result.source.name} -> {result.output.name}: "
            f"원본 {result.source_rows:,}행, {profile.display_name} {result.matched_rows:,}행, "
            f"건너뜀 {result.skipped_rows:,}행"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
