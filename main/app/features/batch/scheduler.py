"""Django 개발 서버가 실행 중일 때 지역 CSV 배치를 예약한다."""
import atexit
import logging
import threading

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from django.conf import settings

from app.common.regions import get_region_profile
from app.framework.config import conf

from .data_refresh import refresh_region_data


logger = logging.getLogger(__name__)
JOB_ID = "regional_data_batch"
# 서버가 꺼져 있던 예약은 하루 안에 다시 켜지면 실행한다.
MISFIRE_GRACE_SECONDS = 24 * 60 * 60
_scheduler = None
_scheduler_lock = threading.Lock()


def _run_region_batch():
    """예약 시각에 설정된 지역 CSV 배치를 실행한다."""
    try:
        # 저장 방식은 공통 진입점이 설정에 따라 CSV 또는 DB로 선택한다.
        refresh_region_data(get_region_profile(settings.BATCH_REGION_KEY))
    except Exception:
        logger.exception("예약된 지역 CSV 배치 실행에 실패했습니다.")


def _trigger(schedule):
    return CronTrigger(
        day=schedule["day"],
        hour=schedule["hour"],
        minute=schedule["minute"],
        timezone=settings.TIME_ZONE,
    )


def _log_schedule(message, schedule):
    logger.info("%s: 매월 %s일 %02d:%02d (%s)", message, schedule["day"],
                schedule["hour"], schedule["minute"], settings.TIME_ZONE)


def _apply_schedule(schedule):
    """설정 파일의 실행 일시가 바뀌면 다음 예약부터 새 일시를 쓴다."""
    with _scheduler_lock:
        if _scheduler is None or not _scheduler.running:
            return
        _scheduler.reschedule_job(JOB_ID, trigger=_trigger(schedule))
    _log_schedule("지역 CSV 배치 예약을 변경했습니다", schedule)


def start_scheduler():
    """현재 프로세스에서 APScheduler를 한 번만 시작한다."""
    global _scheduler
    # 설정을 읽다가 변경 알림이 오면 _apply_schedule이 같은 잠금을 쓰므로 먼저 읽는다.
    schedule = conf.BATCH_SCHEDULE
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            return _scheduler

        scheduler = BackgroundScheduler(timezone=settings.TIME_ZONE)
        scheduler.add_job(
            _run_region_batch,
            trigger=_trigger(schedule),
            id=JOB_ID,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
        )
        scheduler.start()
        _scheduler = scheduler
        conf.subscribe("BATCH_SCHEDULE", _apply_schedule)
        _log_schedule("지역 CSV 배치 예약을 시작했습니다", schedule)
        return scheduler


def stop_scheduler():
    """서버 종료 시 예약 스레드를 정리한다."""
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None and _scheduler.running:
            _scheduler.shutdown(wait=False)
        _scheduler = None


atexit.register(stop_scheduler)
