"""날짜·시각 변환과 표기."""
from datetime import datetime
from functools import lru_cache

DATE_FORMAT = '%Y-%m-%d'
DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'
SOURCE_DATE_FORMATS = ('%Y%m%d', DATE_FORMAT)
UNKNOWN_MONTH = 'unknown'


class DateUtils:
    @staticmethod
    @lru_cache(maxsize=4096)
    def course_month(year, month):
        """Return YYYY-MM only for a fully valid year/month pair, else 'unknown'.

        Memoised: the usage ledger repeats a few hundred year/month pairs across
        half a million rows.
        """
        if year.isascii() and year.isdigit() and len(year) == 4 and month.isascii() and month.isdigit():
            if 1 <= int(year) <= 9999 and 1 <= int(month) <= 12:
                return f'{year}-{int(month):02d}'
        return UNKNOWN_MONTH

    @staticmethod
    @lru_cache(maxsize=16384)
    def iso_date(value, missing='미제공'):
        """Normalize a source date to YYYY-MM-DD, preserving unrecognised text as-is.

        Memoised for the same reason as course_month; strptime is the slowest step
        in reading the ledger.
        """
        for source_format in SOURCE_DATE_FORMATS:
            try:
                return datetime.strptime(value, source_format).strftime(DATE_FORMAT)
            except ValueError:
                pass
        return value or missing

    @staticmethod
    def local_now_text():
        """배치 로그와 manifest에 쓰는 서버 현지 시각."""
        return datetime.now().astimezone().strftime(DATETIME_FORMAT)

    @staticmethod
    def local_today_text():
        return datetime.now().astimezone().strftime(DATE_FORMAT)

    @staticmethod
    def display_datetime(value, missing='-'):
        """기존 ISO 형식을 포함한 날짜 값을 화면용 초 단위 형식으로 바꾼다."""
        if not value:
            return missing
        text = str(value)
        try:
            return datetime.fromisoformat(text).strftime(DATETIME_FORMAT)
        except ValueError:
            return text[:19].replace('T', ' ')

    @staticmethod
    def format_elapsed(seconds):
        """소요 시간을 분과 초 단위의 읽기 쉬운 문장으로 만든다."""
        minutes, remaining = divmod(max(0, round(seconds)), 60)
        if minutes and remaining:
            return f'{minutes}분 {remaining}초'
        return f'{minutes}분' if minutes else f'{remaining}초'
