"""임시 기동 진단. 요청 본문·쿼리·쿠키는 기록하지 않는다."""
import logging
from time import perf_counter
from uuid import uuid4

from app.framework.config import conf

# 기존 로그 수집 설정과 맞도록 모듈을 옮긴 뒤에도 이름을 유지한다.
logger = logging.getLogger('app.runtime.diagnostics')
EXCLUDED_PREFIXES = ('/static/', '/media/')
REQUEST_ID_LENGTH = 12


def trace(event, **fields):
    if conf.CSV_DIAGNOSTICS_ENABLED:
        logger.info('CSV_DIAG %s %s', event, ' '.join(
            f'{key}={value!r}' for key, value in fields.items()))


def new_request_id():
    """로그에서 한 요청의 기록을 묶는 짧은 식별자."""
    return uuid4().hex[:REQUEST_ID_LENGTH]


def request_id(request):
    """진단 미들웨어가 붙인 식별자. 진단이 꺼져 있으면 '-'."""
    return getattr(request, 'csv_diag_id', '-')


class RequestDiagnosticsMiddleware:
    """응답 완료 전에도 진입 로그를 남겨 무응답 요청을 식별한다."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not conf.CSV_DIAGNOSTICS_ENABLED or request.path.startswith(EXCLUDED_PREFIXES):
            return self.get_response(request)
        request.csv_diag_id = new_request_id()
        started = perf_counter()
        trace('request.begin', request_id=request.csv_diag_id,
              method=request.method, path=request.path)
        try:
            response = self.get_response(request)
        except Exception:
            trace('request.error', request_id=request.csv_diag_id,
                  seconds=round(perf_counter() - started, 3))
            raise
        trace('request.end', request_id=request.csv_diag_id,
              status=response.status_code, seconds=round(perf_counter() - started, 3))
        return response
