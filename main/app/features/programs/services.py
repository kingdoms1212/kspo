"""Program search, sorting and summaries shared by page and export."""
from collections import Counter

from app.common.constants import UNKNOWN_FACILITY, UNKNOWN_REGION
from app.common.distributions import district_distribution
from app.framework.utils import NumberUtils, RowUtils

from . import repository

SORT_LABELS = {
    'name': '강좌명순',
    'facility': '시설명순',
    'region': '지역명순',
    'sport': '종목순',
    'fee': '수강료순',
}
WEEKDAYS = ('월', '화', '수', '목', '금', '토', '일')
DEFAULT_SORT = 'name_asc'
BUDGET_UNIT_WON = 1_000


def program_budget_plan(params):
    """예산 범위를 검증하고 천원 입력값을 계산용 원 단위로 변환한다."""
    field_names = ('budget_min', 'budget_max')
    active = any(str(params.get(name, '')).strip() for name in field_names)
    plan = {
        'active': active,
        'valid': True,
        'error': '',
        'minimum_won': None,
        'maximum_won': None,
    }
    if not active:
        return plan

    try:
        minimum = NumberUtils.to_whole_number(params.get('budget_min'))
        maximum = NumberUtils.to_whole_number(params.get('budget_max'))
    except ValueError:
        plan.update(valid=False, error='예산 조건에는 0 이상의 정수만 입력해 주세요.')
        return plan

    errors = []
    if minimum is None and maximum is None:
        errors.append('최소 또는 최대 예산을 입력해 주세요.')
    if minimum is not None and maximum is not None and minimum > maximum:
        errors.append('최소 예산은 최대 예산보다 클 수 없습니다.')

    plan.update(
        valid=not errors,
        error=' '.join(errors),
        minimum_won=None if minimum is None else minimum * BUDGET_UNIT_WON,
        maximum_won=None if maximum is None else maximum * BUDGET_UNIT_WON,
    )
    return plan


def _filter_by_budget(rows, plan):
    """원본 수강료가 입력한 예산 범위에 포함되는 프로그램만 남긴다."""
    filtered = []
    for item in rows:
        # The repository already parsed the fee to an int, or None when absent.
        fee = item.fee
        if fee is None or fee < 0:
            continue
        if plan['minimum_won'] is not None and fee < plan['minimum_won']:
            continue
        if plan['maximum_won'] is not None and fee > plan['maximum_won']:
            continue
        filtered.append(item)
    return filtered


def deduplicate_programs(rows):
    """화면에 표시되는 여섯 항목이 모두 같은 강좌는 첫 행만 유지한다.

    원본 CSV와 저장소 스냅샷은 건드리지 않는다. 검색 정렬 뒤 이 함수를
    적용하므로 같은 그룹에서는 현재 정렬 결과상 첫 번째 강좌가 남는다.
    """
    seen = set()
    unique_rows = []
    for item in rows:
        key = (item.name, item.facility, item.region, item.sport, item.weekday, item.fee)
        if key in seen:
            continue
        seen.add(key)
        unique_rows.append(item)
    return unique_rows


def selected_weekdays(value):
    """요일 선택값을 월요일부터 일요일 순서의 고유 목록으로 정규화한다."""
    text = str(value or '').strip()
    return tuple(day for day in WEEKDAYS if day in text)


def _contains(rows, name, text):
    """대소문자를 가리지 않는 부분 일치. 검색어가 비면 거르지 않는다."""
    if not text:
        return rows
    text = text.lower()
    return [item for item in rows if text in getattr(item, name).lower()]


def _filter_by_weekday(rows, value):
    value = str(value or '').strip()
    weekdays = selected_weekdays(value)
    if len(weekdays) == 1:
        # 한 요일 선택은 해당 요일이 운영 요일에 포함된 강좌를 모두 표시한다.
        return [item for item in rows if weekdays[0] in selected_weekdays(item.weekday)]
    if weekdays:
        # 여러 요일 선택은 선택한 요일 구성과 정확히 같은 강좌만 표시한다.
        return [item for item in rows if selected_weekdays(item.weekday) == weekdays]
    # 기존 북마크나 직접 입력한 비표준 값은 이전의 부분 일치 방식을 유지한다.
    return [item for item in rows if value in item.weekday] if value else rows


def _filter_by_name(rows, params):
    program_query = str(params.get('program_query') or '').strip()
    facility_query = str(params.get('facility_query') or '').strip()
    if program_query or facility_query:
        return _contains(_contains(rows, 'name', program_query), 'facility', facility_query)
    if params.get('query'):
        # 기존 주소의 통합 검색어는 예전 북마크 호환을 위해 유지한다.
        query = str(params['query']).strip().lower()
        return [item for item in rows if query in item.name.lower() or query in item.facility.lower()]
    return rows


def _sort_order(params):
    """정렬 기준과 내림차순 여부. 예전 주소의 sort와 sort_direction 조합도 지원한다."""
    value = params.get('sort') or DEFAULT_SORT
    if value.endswith('_desc'):
        return value.removesuffix('_desc'), True
    if value.endswith('_asc'):
        return value.removesuffix('_asc'), False
    return value, params.get('sort_direction') == 'desc'


# 정렬 방향을 따르는 기준. 모르는 기준은 강좌명순으로 다룬다.
_SORT_KEYS = {
    'name': lambda item: (item.name, item.id),
    'facility': lambda item: (item.facility, item.name, item.id),
    'region': lambda item: (item.region, item.district, item.facility, item.name, item.id),
    'sport': lambda item: (item.sport, item.name, item.facility, item.id),
}
# 정렬 방향과 관계없이 순서가 하나뿐인 기준.
_FIXED_SORT_KEYS = {
    'walk': lambda item: (item.walk_minutes is None, item.walk_minutes or 0, item.name, item.id),
    'capacity': lambda item: (item.capacity is None, -(item.capacity or 0), item.name, item.id),
}


def _sort_programs(rows, sort_key, descending):
    if sort_key == 'fee':
        # 수강료 미제공 강좌는 정렬 방향과 관계없이 마지막에 배치한다.
        priced = [item for item in rows if item.fee is not None]
        unpriced = [item for item in rows if item.fee is None]
        return (sorted(priced, key=lambda item: (item.fee, item.name, item.id), reverse=descending)
                + sorted(unpriced, key=_SORT_KEYS['name'], reverse=descending))
    if sort_key in _FIXED_SORT_KEYS:
        return sorted(rows, key=_FIXED_SORT_KEYS[sort_key])
    return sorted(rows, key=_SORT_KEYS.get(sort_key, _SORT_KEYS['name']), reverse=descending)


def filter_programs(params, budget_plan=None):
    """검색 조건과 유효한 예산 조건을 적용하고 요청한 기준으로 정렬한다."""
    rows = RowUtils.where_equal(repository.programs(), **{
        name: params.get(name) for name in ('region', 'district', 'facility_type')})
    rows = _contains(rows, 'sport', params.get('sport'))
    rows = _contains(rows, 'target', params.get('target'))
    rows = _filter_by_weekday(rows, params.get('weekday'))
    rows = _filter_by_name(rows, params)
    plan = budget_plan if budget_plan is not None else program_budget_plan(params)
    if plan['active'] and plan['valid']:
        rows = _filter_by_budget(rows, plan)
    return deduplicate_programs(_sort_programs(rows, *_sort_order(params)))


def program_regions(programs_rows):
    """Distinct regions present in a set of program rows, excluding the 'unknown' placeholder."""
    return RowUtils.distinct(programs_rows, 'region', UNKNOWN_REGION)


def program_facility_types(programs_rows):
    """The register's facility industry code is a short controlled list, so offer it as a choice."""
    return RowUtils.distinct(programs_rows, 'facility_type', repository.UNKNOWN_FACILITY_TYPE)


def program_district_distribution(results):
    """현재 검색된 프로그램 수를 시군구 지도 입력으로 집계한다."""
    return district_distribution((item.region, item.district, 1) for item in results)


def program_summary(results):
    """Aggregate counts shown on the programs page summary strip."""
    walks = [item.walk_minutes for item in results if item.walk_minutes is not None]
    return {
        'region_distribution': Counter(item.region for item in results).most_common(),
        'fee_count': sum(1 for item in results if item.fee is not None),
        'facility_count': len({(item.facility, item.address) for item in results
                               if item.facility != UNKNOWN_FACILITY}),
        'walk_median': sorted(walks)[len(walks) // 2] if walks else None,
    }
