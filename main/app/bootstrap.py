"""기능을 framework에 연결하는 조립 지점.

framework는 기능 이름을 모른다. settings.py가 이 모듈의 경로를 알려 주고,
framework는 그 경로로 사전 적재 대상과 화면별 준비 조건을 읽는다.
"""
from app.framework.runtime.targets import ReadinessPolicy


def csv_warmup_targets():
    """사전 적재할 목록. 가벼운 자료부터 적재해 해당 화면이 먼저 열리게 한다.

    교통 상세 색인은 목록 조회에 필요하지 않으므로 지연 적재를 유지한다. 넣으면
    시설 상세를 누를 때마다 화면이 미준비로 보인다.
    """
    # Django 초기화 후에만 기능별 저장소를 가져온다.
    from app.features.facilities import repository as facilities
    from app.features.programs import repository as programs
    from app.features.usage import repository as usage

    return facilities.WARMUP_TARGET, usage.WARMUP_TARGET, programs.WARMUP_TARGET


READINESS_POLICY = ReadinessPolicy(
    # 경로 앞부분 -> 그 화면이 필요한 목록. 먼저 맞는 항목을 쓰므로 긴 경로를 앞에 둔다.
    routes=(
        ('/programs', ('programs',)),
        ('/export/programs', ('programs',)),
        ('/facilities', ('facilities',)),
        ('/export/facilities', ('facilities',)),
        ('/export/facility-transit', ('facilities',)),
        ('/dashboard/plan/preview', ('facilities', 'usage')),
        ('/dashboard/plan/restore', ('facilities', 'usage')),
        ('/dashboard/plan', ('facilities',)),
        ('/dashboard', ('usage',)),
    ),
    # 자료를 읽지 않는 경로. 배치 관리는 적재가 안 될 때 원인을 보는 곳이고, 개요는
    # 자료가 없을 때야말로 읽혀야 하는 문서이므로 막지 않는다.
    exempt_prefixes=('/healthz', '/readyz', '/static', '/media',
                     '/policies', '/overview', '/batch-test', '/admin'),
    # 설계 마법사는 fetch로 JSON을 기대한다. 그 형식을 지켜야 문구가 뜬다.
    json_prefixes=('/dashboard/plan',),
)
