"""배치 출력 폴더의 파일 규약: 경로, 로그, 동시 실행 잠금."""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from app.framework.utils import DateUtils

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "Batch"
LOCK_FILE = "regional_batch.lock"
LOG_DIR = "logs"
LOG_FILE = "regional_batch.log"
LOCK_STALE_SECONDS = 6 * 60 * 60


def log_path(output_dir: Path) -> Path:
    return Path(output_dir) / LOG_DIR / LOG_FILE


def write_log(output_dir: Path, message: str) -> None:
    """배치 실행 결과를 한글 로그로 남긴다."""
    path = log_path(output_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(f"{DateUtils.local_now_text()} {message}\n")


def lock_is_active(output_dir: Path) -> bool:
    """오래 남은 잠금은 중단된 배치의 흔적으로 보고 무시한다."""
    try:
        age = datetime.now().timestamp() - (Path(output_dir) / LOCK_FILE).stat().st_mtime
    except FileNotFoundError:
        return False
    return age <= LOCK_STALE_SECONDS


@contextmanager
def batch_lock(output_dir: Path):
    """기동 배치와 예약 배치가 동시에 실행되지 않게 막는다."""
    lock_path = output_dir / LOCK_FILE
    descriptor = None
    for _ in range(2):
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(descriptor, f"pid={os.getpid()}".encode("ascii"))
            break
        except FileExistsError:
            if lock_is_active(output_dir):
                raise RuntimeError(f"지역 CSV 배치가 이미 실행 중입니다: {lock_path}")
            lock_path.unlink(missing_ok=True)
    if descriptor is None:
        raise RuntimeError(f"배치 잠금 파일을 만들 수 없습니다: {lock_path}")
    try:
        yield
    finally:
        os.close(descriptor)
        lock_path.unlink(missing_ok=True)
