"""Facility usage snapshot from the sports-voucher ledger.

The ledger stores one row per course per opening month. Everything the
dashboard shows is a count over that ledger: how many facilities and courses
appear, and how many applications were recorded. The regional target and
recipient counts the dashboard used to show came from a coverage file that is
no longer in `data/`, so those figures are not computed from another source.
"""
from collections import Counter

from django.conf import settings

from app.common.constants import UNKNOWN_DISTRICT, UNKNOWN_REGION, UNKNOWN_SPORT
from app.common.regions import SERVICE_REGION
from app.framework.datasource.repository import DataRepository
from app.framework.utils import DateUtils, NumberUtils, TextUtils
from app.framework.utils.date_utils import UNKNOWN_MONTH

# 대시보드도 다른 화면과 같은 배치 출력 파일 설정을 사용한다.
USAGE_FILE = settings.DATA_FILES['usage']

COLUMNS = ('CTPRVN_CD', 'CTPRVN_NM', 'SIGNGU_CD', 'SIGNGU_NM', 'FCLTY_NM',
           'FCLTY_ADDR', 'FCLTY_DETAIL_ADDR', 'ITEM_NM', 'COURSE_NO',
           'COURSE_ESTBL_YEAR', 'COURSE_ESTBL_MT', 'COURSE_REQST_NMPR_CO')
(CTPRVN_CD, CTPRVN_NM, SIGNGU_CD, SIGNGU_NM, FCLTY_NM, FCLTY_ADDR, FCLTY_DETAIL_ADDR,
 ITEM_NM, COURSE_NO, ESTBL_YEAR, ESTBL_MT, REQST_CO) = range(len(COLUMNS))


def usage_key(row):
    """Conservative facility identity; the same rule the course grouping uses."""
    values = tuple(TextUtils.normalize(row[column]) for column in
                   (CTPRVN_CD, SIGNGU_CD, FCLTY_NM, FCLTY_ADDR, FCLTY_DETAIL_ADDR))
    return values if all(values[:4]) else None


def _area():
    return {'facilities': set(), 'courses': set(), 'requests': None,
            'months': set(), 'sports': Counter(), 'sport_details': {}}


def _finish(region, district, area):
    observed = sorted(area['months'])
    return {
        'region': region or UNKNOWN_REGION,
        'district': district or UNKNOWN_DISTRICT,
        'facilities': len(area['facilities']),
        'courses': len(area['courses']),
        'requests': area['requests'],
        'sports': area['sports'],
        # Keep missing application counts distinct from zero, including sports
        # that have facilities/courses but no reported application count.
        'sport_details': [
            {'name': name, 'facilities': len(sport['facilities']),
             'courses': len(sport['courses']), 'requests': sport['requests']}
            for name, sport in sorted(area['sport_details'].items())
        ],
        'first_month': observed[0] if observed else '',
        'last_month': observed[-1] if observed else '',
    }


class UsageRepository(DataRepository):
    """시군구별 이용현황 집계."""

    source = USAGE_FILE
    columns = COLUMNS
    key = 'usage'
    label = '이용현황'

    def load(self):
        """One pass over the ledger, aggregated per district.

        District keys are disjoint, so a region total is the sum of its districts
        and no facility or course is counted twice across regions.
        """
        areas = {}
        months = set()
        ledger_rows = 0
        unidentified = 0
        for row in self.read_rows():
            if row[CTPRVN_NM].strip() not in SERVICE_REGION.source_name_aliases:
                continue
            row = list(row)
            row[CTPRVN_NM] = SERVICE_REGION.display_name
            ledger_rows += 1
            key = usage_key(row)
            if key is None:
                unidentified += 1
                continue
            area = areas.get((row[CTPRVN_NM], row[SIGNGU_NM]))
            if area is None:
                areas[(row[CTPRVN_NM], row[SIGNGU_NM])] = area = _area()
            area['facilities'].add(key)
            course_key = (*key, row[COURSE_NO])
            area['courses'].add(course_key)
            sport_name = row[ITEM_NM] or UNKNOWN_SPORT
            sport = area['sport_details'].setdefault(
                sport_name, {'facilities': set(), 'courses': set(), 'requests': None})
            sport['facilities'].add(key)
            sport['courses'].add(course_key)
            month = DateUtils.course_month(row[ESTBL_YEAR], row[ESTBL_MT])
            if month != UNKNOWN_MONTH:
                area['months'].add(month)
                months.add(month)
            requested = NumberUtils.to_int(row[REQST_CO])
            if requested is not None:
                area['requests'] = (area['requests'] or 0) + requested
                area['sports'][sport_name] += requested
                sport['requests'] = (sport['requests'] or 0) + requested
        return {
            'areas': [_finish(region, district, area)
                      for (region, district), area in sorted(areas.items())],
            'months': sorted(months),
            'ledger_rows': ledger_rows,
            'unidentified': unidentified,
            'source': self.source,
        }


_repository = UsageRepository()
WARMUP_TARGET = _repository.warmup_target()


def usage_snapshot():
    return _repository.get()


def usage_version():
    """이용현황 자료의 현재 세대. 분석하는 동안 자료가 바뀌었는지 확인할 때 쓴다."""
    return _repository.version()
