"""이용현황을 선택 지역으로 집계한다. 화면·설계서·AI 분석이 같은 값을 쓴다."""
from collections import Counter

from app.common.constants import UNKNOWN_DISTRICT, UNKNOWN_REGION, UNKNOWN_SPORT
from app.common.distributions import district_distribution
from app.common.regions import SERVICE_REGION
from app.framework.utils import NumberUtils

from . import repository

UNKNOWN_PERIOD = '기준일 미확인'


def selected_districts(value):
    values = value.split(',') if isinstance(value, str) else value
    return sorted({name.strip() for name in values if name.strip()})


def dashboard_data(region='', district=''):
    districts = selected_districts(district)
    snapshot = repository.usage_snapshot()
    seoul_areas = [area for area in snapshot['areas'] if area['region'] == SERVICE_REGION.display_name]
    areas = [area for area in seoul_areas
             if not districts or area['district'] in districts]
    sports = Counter()
    for area in areas:
        sports.update(area['sports'])
    sport_rows = sport_totals(areas)
    region_districts = {}
    for area in seoul_areas:
        if area['region'] != UNKNOWN_REGION and area['district'] != UNKNOWN_DISTRICT:
            region_districts.setdefault(area['region'], set()).add(area['district'])
    months = sorted({month for area in areas for month in (area['first_month'], area['last_month']) if month})
    return {
        'areas': areas,
        'facilities': NumberUtils.sum_known(area['facilities'] for area in areas),
        'courses': NumberUtils.sum_known(area['courses'] for area in areas),
        'requests': NumberUtils.sum_known(area['requests'] for area in areas),
        'sports': sports.most_common(),
        'sport_rows': sport_rows,
        'region_district_options': {name: sorted(names) for name, names in region_districts.items()},
        'sport_count': sum(row['name'] != UNKNOWN_SPORT for row in sport_rows),
        'region_options': [SERVICE_REGION.display_name],
        'period': [f'{months[0]} ~ {months[-1]}'] if months else [UNKNOWN_PERIOD],
        # 대시보드 전용 신청인원 집계를 공통 지도의 입력 형식으로 전달한다.
        'region_distribution': region_distribution(seoul_areas),
        'district_distribution': district_distribution(
            (area['region'], area['district'], area['requests']) for area in seoul_areas),
        'load_report': {'ledger_rows': snapshot['ledger_rows'],
                        'unidentified': snapshot['unidentified'],
                        'source': snapshot['source']},
    }


def region_distribution(areas):
    """Applications per province, most first, skipping areas with no count."""
    totals = Counter()
    for area in areas:
        if area['requests'] is not None and area['region'] != UNKNOWN_REGION:
            totals[area['region']] += area['requests']
    return totals.most_common()


def courses_per_facility(facilities, courses):
    """Report the ratio only when both counts are known and the denominator is valid."""
    return NumberUtils.ratio(courses, facilities)


def requests_per_course(courses, requests):
    """Applications recorded per course; not a count of distinct participants."""
    return NumberUtils.ratio(requests, courses)


def requests_per_facility(facilities, requests):
    """Recorded applications per facility, not distinct people per facility."""
    return NumberUtils.ratio(requests, facilities)


def sport_totals(areas):
    """Aggregate all sports over the selected districts, retaining missing data.

    District identities are disjoint, as in the dashboard facility totals.
    A facility offering several sports counts once in each of those sports;
    summing these rows is therefore not a distinct facility total.
    """
    grouped = {}
    for area in areas:
        for sport in area.get('sport_details', []):
            grouped.setdefault(sport['name'], []).append(sport)
    return [
        {'name': name, **{
            field: NumberUtils.sum_known(row[field] for row in rows)
            for field in ('facilities', 'courses', 'requests')
        }}
        for name, rows in sorted(grouped.items())
    ]


def requests_per_sport(sport_count, requests):
    """Recorded applications divided by the number of named sports."""
    return NumberUtils.ratio(requests, sport_count)
