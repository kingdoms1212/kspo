"""공통 지도 모듈이 입력으로 받는 지역 분포."""
from collections import Counter

from .constants import UNKNOWN_DISTRICT, UNKNOWN_REGION


def district_distribution(entries):
    """`(지역, 시군구, 수)`를 `{지역: [(시군구, 합계), ...]}`로 집계한다.

    무엇을 셀지는 호출하는 기능이 정한다. 수가 None이면 집계하지 않는다.
    """
    totals = {}
    for region, district, count in entries:
        if region == UNKNOWN_REGION or district == UNKNOWN_DISTRICT or count is None:
            continue
        totals.setdefault(region, Counter())[district] += count
    return {region: counts.most_common() for region, counts in sorted(totals.items())}
