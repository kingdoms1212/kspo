"""배포 환경이 확인하는 상태 점검 응답."""
from django.http import JsonResponse
from django.views.decorators.cache import never_cache

from . import readiness


@never_cache
def healthz(request):
    """자료가 준비되기 전에는 실패로 답한다.

    Render는 이 경로로 새 인스턴스의 투입 시점을 정한다. 준비 전에 200을
    돌려주면 목록이 아직 없는 인스턴스로 트래픽이 넘어가고, 배포할 때마다
    모든 사용자가 초기화 화면을 보게 된다. 예전에는 적재가 끝나야 워커가
    응답을 시작해 이 보호가 자연히 걸렸는데, 적재를 스레드로 옮기면서
    보호가 사라지므로 여기서 명시한다.
    """
    state = readiness.state()
    healthy = readiness.is_open(state)
    return JsonResponse({'status': 'ok' if healthy else state},
                        status=200 if healthy else 503)


@never_cache
def readyz(request):
    """준비 상태의 세부 내역. 배치·배포 스크립트와 운영 점검이 함께 쓴다."""
    detail = readiness.report()
    return JsonResponse(detail, status=200 if readiness.is_open(detail['state']) else 503)
