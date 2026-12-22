"""목록 자료가 아직 없을 때 화면이 이유를 말하게 한다.

막는 경우는 둘뿐이다. 적재가 진행 중이거나(`loading`), 원본 CSV가 아예
없는(`missing`) 경우다. 감시 스레드가 없거나 너무 오래 걸리면(`stalled`)
막지 않고 통과시킨다 -- 그 경로에서는 요청이 직접 읽으므로, 막으면 아무도
적재하지 않아 화면이 영원히 안내문에 머문다.

응답 형태는 요청이 기대하는 것에 맞춘다. 전체 페이지에 안내 화면을 주는 것은
맞지만, htmx 조각 자리에 문서를 통째로 넣으면 화면이 깨지고, 설계 마법사의
JSON 호출이나 엑셀 내려받기에 HTML을 주면 오류가 엉뚱하게 보인다.
"""
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render

from app.framework.config import conf

from . import readiness
from .diagnostics import request_id, trace
from .targets import readiness_policy

LOADING_MESSAGE = '시스템 초기화 중입니다. 잠시 후 다시 시도해 주세요.'
MISSING_MESSAGE = ('서비스 데이터가 준비되지 않았습니다. '
                   '운영 데이터 최신화를 실행해 주세요.')


class CsvReadinessMiddleware:
    """자료가 준비되기 전 요청에 이유를 담은 503을 돌려준다."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        policy = readiness_policy()
        if policy.is_exempt(path):
            return self.get_response(request)
        keys = policy.required_targets(path)
        if keys is None:
            return self.get_response(request)
        trace('gate.begin', request_id=request_id(request), targets=keys)
        state = readiness.state(keys)
        trace('gate.result', request_id=request_id(request),
              state=state, active=readiness.warmup_active(), elapsed=readiness.warmup_elapsed())
        if readiness.is_open(state):
            return self.get_response(request)
        return self._refusal(request, policy, state)

    def _refusal(self, request, policy, state):
        path = request.path
        retry_after = conf.CSV_RETRY_AFTER_SECONDS
        message = LOADING_MESSAGE if state == readiness.LOADING else MISSING_MESSAGE
        if request.headers.get('HX-Request') == 'true':
            # 조각을 기다리는 자리에 문서를 넣지 않는다. 브라우저가 주소를 다시
            # 열게 해서 안내 화면을 온전한 페이지로 받게 한다.
            response = HttpResponse(status=503)
            response['HX-Refresh'] = 'true'
        elif (policy.expects_json(path)
              or request.headers.get('Accept', '').startswith('application/json')):
            response = JsonResponse({'error': message, 'state': state}, status=503)
        elif path.endswith('.xlsx'):
            response = HttpResponse(message, status=503,
                                    content_type='text/plain; charset=utf-8')
        else:
            response = render(request, 'runtime/not_ready.html', {
                'state': state,
                'message': message,
                'retry': state == readiness.LOADING,
                'retry_after': retry_after,
            }, status=503)
        # 준비된 뒤에도 안내가 남지 않도록 어떤 계층에도 보관시키지 않는다.
        response['Cache-Control'] = 'no-store'
        response['Retry-After'] = str(retry_after)
        return response
