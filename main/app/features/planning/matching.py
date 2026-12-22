"""종목에 맞는 시설 후보와 선택 토큰."""
from django.core import signing

from app.common.regions import region_key
from app.features.facilities import repository as facilities
from app.features.usage.services import selected_districts
from app.framework.config import conf

# 이미 발급한 선택 토큰과의 규약이므로 바꾸지 않는다.
FACILITY_TOKEN_SALT = 'program-plan'

# Only explicit sport/type evidence qualifies; a generic gym is not inferred
# to support basketball, nor does a historical application imply availability.
SPORT_TYPES = {
    '농구': ('농구', '농구장'), '수영': ('수영', '수영장', '수영장업'),
    '태권도': ('태권도', '태권도장'), '축구': ('축구', '축구장'),
    '풋살': ('풋살', '풋살장'), '배드민턴': ('배드민턴', '배드민턴장'),
    '탁구': ('탁구', '탁구장', '탁구장업'), '테니스': ('테니스', '테니스장'),
    '골프': ('골프', '골프장', '골프연습장', '골프연습장업', '골프장업'),
    '헬스': ('헬스', '체력단련장', '체력단련장업'),
    '복싱': ('복싱', '권투', '권투장'), '유도': ('유도', '유도장'),
    '합기도': ('합기도', '합기도장'), '검도': ('검도', '검도장'),
    '야구': ('야구', '야구장'), '볼링': ('볼링', '볼링장', '볼링장업'),
}


def candidates(region, district, sport):
    districts = selected_districts(district)
    types = SPORT_TYPES.get(sport, ())
    if not region or not types:
        return []
    return [row for row in facilities.facilities()
            if region_key(row.region) == region_key(region)
            and (not districts or row.district in districts)
            and row.state == facilities.OPERATING
            and (row.facility_type in types or row.industry in types)]


def _identity(row):
    # Repository IDs depend on row order. Bind selection to its displayed
    # identity as well, so a changed source cannot silently choose another site.
    return [row.id, row.name, row.address]


def facility_token(row):
    return signing.dumps(_identity(row), salt=FACILITY_TOKEN_SALT)


def facility_from_token(token, eligible):
    """토큰이 가리키는 후보. 만료·변조·자료 변경이면 예외를 올린다."""
    identity = signing.loads(token, salt=FACILITY_TOKEN_SALT, max_age=conf.PLAN_FACILITY_TOKEN_SECONDS)
    row = eligible.get(identity[0])
    if row is None or identity != _identity(row):
        raise ValueError('Facility identity changed')
    return row
