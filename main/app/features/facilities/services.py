"""Facility search and transport linking shared by page and export."""
import threading

from app.common.constants import UNKNOWN_REGION
from app.framework.utils import RowUtils

from . import repository, transit


def filter_facilities(
    rows, region='', district='', industry='', flag='', state='', owner='', query=''
):
    """Apply the filters shared by the facilities page and its Excel export."""
    rows = RowUtils.where_equal(rows, region=region, district=district, industry=industry,
                                flag=flag, state=state, owner=owner)
    if query:
        query = query.lower()
        rows = [row for row in rows if query in row.name.lower() or query in row.address.lower()]
    return rows


def facility_regions(rows):
    return RowUtils.distinct(rows, 'region', UNKNOWN_REGION)


def facility_industries(rows):
    return RowUtils.distinct(rows, 'industry', repository.UNKNOWN_INDUSTRY)


def facility_flags(rows):
    """Register categories: public facilities against filed private ones."""
    return RowUtils.distinct(rows, 'flag', repository.UNKNOWN_FLAG)


def facility_states(rows):
    """Operating states the register records, closed ones included."""
    return RowUtils.distinct(rows, 'state', repository.UNKNOWN_STATE)


def facility_owners(rows):
    """Owning bodies present in the register.

    Most public facilities belong to a local authority and private ones record
    no owner at all, so this filter earns its place the other way round: it is
    how the handful held by a national body can be found.
    """
    return RowUtils.distinct(rows, 'owner', repository.UNKNOWN_OWNER)


# 시설 목록 객체가 바뀌면 교통 연결용 좌표도 함께 갱신한다.
_positions_lock = threading.Lock()
_positions_rows = None
_positions_value = frozenset()


def _positions():
    global _positions_rows, _positions_value
    rows = repository.facilities()
    if rows is _positions_rows:
        return _positions_value
    with _positions_lock:
        if rows is not _positions_rows:
            _positions_value = frozenset(row.geo_key for row in rows if row.geo_key)
            _positions_rows = rows
    return _positions_value


def _positions_cache_clear():
    global _positions_rows, _positions_value
    with _positions_lock:
        _positions_rows = None
        _positions_value = frozenset()


_positions.cache_clear = _positions_cache_clear


def facility_transit(facility):
    """Nearby stops for this exact site, or the reason none are shown.

    The link is geometric -- name plus position -- because the two registers
    write addresses in different systems and a name repeats within a district.
    """
    if facility is None:
        return None
    return transit.stops_for(facility, _positions())


def cache_clear():
    _positions.cache_clear()
    transit.cache_clear()
