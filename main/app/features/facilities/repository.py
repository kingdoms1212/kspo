"""Facility snapshot data access (CSV repository, not Django ORM).

Source: the national sports facility register, which covers public facilities
alongside the far larger set of private ones filed under 신고 and 등록.

Two things about this register need care.

Rows flagged deleted (`DEL_AT = Y`) are excluded and counted rather than shown,
because the register keeps them for history. Closed facilities (`폐업`) are
kept and filtered on screen instead, since mixing them into a policy view would
overstate what is actually operating.

Districts come from `FCLTY_MANAGE_SIGNGU_NM`, not the plain `SIGNGU_NM`. The
plain field sits at city level or disagrees with the address outright -- 7,503
rows name a different district than their own road address.

The key that links a facility to its nearby transport is geometric; see
app.features.facilities.transit for why an address or a name cannot carry that join.
"""
from collections import namedtuple

from django.conf import settings

from app.common.constants import (
    NOT_PROVIDED, UNKNOWN_ADDRESS, UNKNOWN_DISTRICT, UNKNOWN_FACILITY, UNKNOWN_REGION,
)
from app.framework.datafiles.repository import CsvListRepository
from app.framework.utils import NumberUtils

from .transit import geo_key

FACILITY_FILE = settings.DATA_FILES['facilities']

COLUMNS = ('FCLTY_NM', 'FCLTY_FLAG_NM', 'INDUTY_NM', 'FCLTY_TY_NM', 'FCLTY_STATE_VALUE',
           'RDNMADR_ONE_NM', 'RDNMADR_TWO_NM', 'FCLTY_ADDR_ONE_NM', 'CTPRVN_NM', 'SIGNGU_NM',
           'FCLTY_MANAGE_CTPRVN_CD', 'FCLTY_MANAGE_SIGNGU_CD', 'FCLTY_MANAGE_SIGNGU_NM',
           'FCLTY_MANAGE_EMD_NM', 'FCLTY_OPER_STLE_VALUE', 'POSESN_MBY_NM', 'RSPNSBLTY_NM',
           'RSPNSBLTY_TEL_NO', 'FCLTY_TEL_NO', 'FCLTY_HMPG_URL', 'NDOR_SDIV_NM',
           'ACMD_NMPR_CO', 'FCLTY_AR_CO', 'NATION_ALSFC_AT', 'FCLTY_LA', 'FCLTY_LO', 'DEL_AT')
(FCLTY_NM, FLAG_NM, INDUTY_NM, FCLTY_TY_NM, STATE_VALUE, RDNMADR_ONE, RDNMADR_TWO,
 ADDR_ONE, CTPRVN_NM, SIGNGU_NM, MANAGE_CTPRVN_CD, MANAGE_SIGNGU_CD, MANAGE_SIGNGU_NM,
 MANAGE_EMD_NM, OPER_STLE, POSESN_MBY_NM, DEPT_NM, DEPT_TEL, FCLTY_TEL, HMPG_URL,
 NDOR_SDIV, ACMD_CO, AR_CO, NATION_AT, FCLTY_LA, FCLTY_LO, DEL_AT) = range(len(COLUMNS))

OPERATING = '정상운영'
YES = 'Y'
UNKNOWN_FLAG = '구분 미제공'
UNKNOWN_STATE = '운영상태 미제공'
UNKNOWN_INDUSTRY = '업종 미제공'
UNKNOWN_TYPE = '유형 미제공'
UNKNOWN_OWNER = '보유주체 미제공'
UNKNOWN_OPERATION = '운영형태 미제공'

Facility = namedtuple('Facility', (
    'id', 'geo_key', 'name', 'flag', 'state', 'region', 'district', 'emd', 'address',
    'industry', 'facility_type', 'owner', 'operation', 'indoor', 'department', 'phone',
    'area', 'capacity', 'homepage', 'national'))


def _address(row):
    """Road address preferred, lot address next, administrative names last."""
    road = ' '.join(filter(None, [row[RDNMADR_ONE], row[RDNMADR_TWO]]))
    if road:
        return road
    names = [row[CTPRVN_NM], row[MANAGE_SIGNGU_NM] or row[SIGNGU_NM], row[MANAGE_EMD_NM]]
    return row[ADDR_ONE] or ' '.join(filter(None, names)) or UNKNOWN_ADDRESS


class FacilityRepository(CsvListRepository):
    """삭제된 행을 뺀 시설 목록."""

    filename = FACILITY_FILE
    columns = COLUMNS
    key = 'facilities'
    label = '시설 현황'

    def load(self):
        rows = []
        register_rows = 0
        deleted = 0
        closed = 0
        unlinked = 0
        for row in self.read_rows():
            register_rows += 1
            if row[DEL_AT] == YES:
                deleted += 1
                continue
            key = geo_key(row[FCLTY_NM], row[FCLTY_LA], row[FCLTY_LO])
            if key is None:
                unlinked += 1
            if row[STATE_VALUE] and row[STATE_VALUE] != OPERATING:
                closed += 1
            rows.append(Facility(
                id=f'facility-{len(rows)}',
                geo_key=key,
                name=row[FCLTY_NM] or UNKNOWN_FACILITY,
                flag=row[FLAG_NM] or UNKNOWN_FLAG,
                state=row[STATE_VALUE] or UNKNOWN_STATE,
                region=row[CTPRVN_NM] or UNKNOWN_REGION,
                # The management district is the one that agrees with the address.
                district=row[MANAGE_SIGNGU_NM] or row[SIGNGU_NM] or UNKNOWN_DISTRICT,
                emd=row[MANAGE_EMD_NM],
                address=_address(row),
                industry=row[INDUTY_NM] or UNKNOWN_INDUSTRY,
                facility_type=row[FCLTY_TY_NM] or UNKNOWN_TYPE,
                owner=row[POSESN_MBY_NM] or UNKNOWN_OWNER,
                operation=row[OPER_STLE] or UNKNOWN_OPERATION,
                indoor=row[NDOR_SDIV] or NOT_PROVIDED,
                department=row[DEPT_NM] or NOT_PROVIDED,
                phone=row[FCLTY_TEL] or row[DEPT_TEL] or NOT_PROVIDED,
                area=NumberUtils.to_int(row[AR_CO]),
                capacity=NumberUtils.to_int(row[ACMD_CO]),
                homepage=row[HMPG_URL],
                national=row[NATION_AT] == YES,
            ))
        report = {
            'register_rows': register_rows,
            'facilities': len(rows),
            'deleted': deleted,
            'closed': closed,
            'unlinked': unlinked,
            'source': self.filename,
        }
        return rows, report


_repository = FacilityRepository()
WARMUP_TARGET = _repository.warmup_target()


def facilities():
    """Every facility the register does not flag as deleted, closed ones included."""
    return _repository.rows()


def load_report():
    """Row accounting shown with the results so the page states its own coverage."""
    return _repository.report()
