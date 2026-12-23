"""웹 화면에서 운영 지역 데이터 배치를 즉시 실행하고 상태를 기록한다."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.utils import timezone

from app.common.regions import get_region_profile
from app.framework.datasource.csv_source.manifest import MANIFEST_FILE
from app.framework.utils import FileUtils
from app.framework.utils.date_utils import DATETIME_FORMAT

from .data_refresh import refresh_region_data
from .files import LOG_DIR, lock_is_active


STATUS_FILE = "manual_batch_status.json"
STATUS_STALE_SECONDS = 30
WORKER_LOG_FILE = "manual_batch_worker.log"
MAX_ERROR_LENGTH = 2000

IDLE = "idle"
QUEUED = "queued"
RUNNING = "running"
SUCCESS = "success"
FAILED = "failed"
ACTIVE_STATUSES = frozenset({QUEUED, RUNNING})
_thread_lock = threading.Lock()


class BatchAlreadyRunning(RuntimeError):
    """예약 또는 수동 배치가 이미 실행 중임을 나타낸다."""


def _output_dir() -> Path:
    """웹 서비스가 실제로 읽는 배치 출력 경로를 반환한다."""
    return Path(settings.DATA_DIR)


def _status_path() -> Path:
    return _output_dir() / STATUS_FILE


def _now() -> str:
    return timezone.localtime().strftime(DATETIME_FORMAT)


def _new_status(**values) -> dict:
    """화면과 상태 파일이 함께 쓰는 형식. 지정하지 않은 항목은 실행 전 값이다."""
    return {
        "status": IDLE,
        "requested_at": None,
        "started_at": None,
        "finished_at": None,
        "job_id": None,
        "generation": None,
        "error": "",
        "progress_percent": 0,
        "progress_message": "실행 대기",
        **values,
    }


def _write_status(status: dict) -> None:
    """다른 웹 프로세스도 읽을 수 있도록 상태를 원자적으로 저장한다."""
    path = _status_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    FileUtils.write_json_atomic(path, status)


def read_manual_batch_status() -> dict:
    """최근 수동 실행 상태를 읽고 없거나 손상되면 기본 상태를 반환한다."""
    path = _status_path()
    try:
        status = FileUtils.read_json(path)
        if isinstance(status, dict):
            if status.get("status") in ACTIVE_STATUSES and not lock_is_active(_output_dir()):
                age = timezone.now().timestamp() - path.stat().st_mtime
                if age > STATUS_STALE_SECONDS:
                    status.update({
                        "status": FAILED,
                        "finished_at": _now(),
                        "error": "별도 배치 프로세스가 시작되지 않았거나 중단되었습니다.",
                        "progress_message": "배치 중단",
                    })
                    _write_status(status)
            return status
    except (OSError, json.JSONDecodeError):
        pass
    return _new_status()


def batch_is_running() -> bool:
    """수동 또는 예약 배치가 현재 실행 중인지 반환한다."""
    return (
        read_manual_batch_status().get("status") in ACTIVE_STATUSES
        or lock_is_active(_output_dir())
    )


def _manifest_generation() -> str | None:
    try:
        return FileUtils.read_json(_output_dir() / MANIFEST_FILE).get("generation")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def _run_manual_batch(job_id: str, requested_at: str) -> None:
    """예약 배치와 같은 함수로 운영 데이터를 갱신하고 실행 결과를 남긴다."""
    job = {"job_id": job_id, "requested_at": requested_at, "started_at": _now()}

    def write_running_progress(percent: int, message: str) -> None:
        _write_status(_new_status(
            **job, status=RUNNING, progress_percent=percent, progress_message=message,
        ))

    write_running_progress(0, "배치 시작 준비 중")
    try:
        results = refresh_region_data(
            get_region_profile(settings.BATCH_REGION_KEY),
            output_dir=_output_dir(),
            progress_callback=write_running_progress,
            # 사용자가 직접 요청한 최신화는 원본이 같아도 다시 정제한다.
            force_refresh=True,
        )
    except Exception as error:
        _write_status(_new_status(
            **job, status=FAILED, finished_at=_now(),
            error=str(error)[:MAX_ERROR_LENGTH],
            progress_percent=read_manual_batch_status().get("progress_percent", 0),
            progress_message="배치 실패",
        ))
    else:
        _write_status(_new_status(
            **job, status=SUCCESS, finished_at=_now(),
            generation=_manifest_generation(),
            progress_percent=100,
            progress_message="원본 변경 없음" if results == [] else "배치 완료",
        ))


def _process_options(worker_log) -> dict:
    """웹 서버가 종료돼도 배치가 계속되도록 프로세스를 분리한다."""
    options = {
        "cwd": str(settings.BASE_DIR),
        "stdin": subprocess.DEVNULL,
        "stdout": worker_log,
        "stderr": subprocess.STDOUT,
        "close_fds": True,
    }
    if os.name == "nt":
        options["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        )
    else:
        options["start_new_session"] = True
    return options


def start_manual_batch() -> str:
    """운영 배치를 웹 서버와 분리된 프로세스로 실행한다."""
    with _thread_lock:
        if batch_is_running():
            raise BatchAlreadyRunning("지역 데이터 배치가 이미 실행 중입니다.")

        job_id = uuid4().hex
        requested_at = _now()
        queued_status = _new_status(status=QUEUED, requested_at=requested_at, job_id=job_id)
        _write_status(queued_status)
        log_dir = _output_dir() / LOG_DIR
        log_dir.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            str(Path(settings.BASE_DIR) / "manage.py"),
            "run_manual_region_batch",
            "--job-id",
            job_id,
            "--requested-at",
            requested_at,
            "--verbosity",
            "0",
            "--no-color",
        ]
        try:
            with (log_dir / WORKER_LOG_FILE).open("ab") as worker_log:
                subprocess.Popen(command, **_process_options(worker_log))
        except Exception as error:
            queued_status.update({
                "status": FAILED,
                "finished_at": _now(),
                "error": f"배치 작업을 시작하지 못했습니다: {error}",
                "progress_message": "실행 시작 실패",
            })
            _write_status(queued_status)
            raise
        return job_id
