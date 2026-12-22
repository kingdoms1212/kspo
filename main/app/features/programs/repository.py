"""Program snapshot data access.

Source: the public sports facility programme register. One row is one offering
at one facility for one period. The register repeats an identical offering many
times over (107,000+ byte-identical rows), so this repository collapses rows
whose every displayed field matches and reports how many it removed.

Records are namedtuples rather than dicts on purpose: at 294,000 rows the same
data costs about 80MB as tuples and about 320MB as dicts. Django templates
resolve `item.name` through attribute access, so the page code is unchanged.
"""
from collections import namedtuple

from django.conf import settings

from app.common.calculations import nearest_stop_minutes
from app.common.constants import (
    NOT_PROVIDED, UNKNOWN_ADDRESS, UNKNOWN_DISTRICT, UNKNOWN_FACILITY, UNKNOWN_REGION, UNKNOWN_SPORT,
)
from app.common.identity import facility_key
from app.framework.datafiles.repository import CsvListRepository
from app.framework.utils import DateUtils, NumberUtils, TextUtils

PROGRAM_FILE = settings.DATA_FILES['programs']
UNKNOWN_FACILITY_TYPE = '시설유형 미제공'

WALK_COLUMNS = tuple(f'WLKG_MVMN_{rank}R_TIME' for rank in range(1, 6))
COLUMNS = ('CTPRVN_CD', 'CTPRVN_NM', 'SIGNGU_CD', 'SIGNGU_NM', 'FCLTY_NM', 'FCLTY_ADDR',
           'FCLTY_TEL_NO', 'INDUTY_NM', 'PROGRM_TY_NM', 'PROGRM_NM', 'PROGRM_TRGET_NM',
           'PROGRM_BEGIN_DE', 'PROGRM_END_DE', 'PROGRM_ESTBL_WKDAY_NM',
           'PROGRM_ESTBL_TIZN_VALUE', 'PROGRM_RCRIT_NMPR_CO', 'PROGRM_PRC',
           'PROGRM_PRC_TY_NM', 'HMPG_URL', 'BSTP_SUBWAYST_1R_NM') + WALK_COLUMNS
(CTPRVN_CD, CTPRVN_NM, SIGNGU_CD, SIGNGU_NM, FCLTY_NM, FCLTY_ADDR, FCLTY_TEL_NO,
 INDUTY_NM, PROGRM_TY_NM, PROGRM_NM, PROGRM_TRGET_NM, BEGIN_DE, END_DE, WKDAY_NM,
 TIZN, RCRIT_CO, PRC, PRC_TY_NM, HMPG_URL, STOP_NM) = range(20)
WALK = range(20, 25)

Program = namedtuple('Program', (
    'id', 'facility', 'region', 'district', 'address', 'phone', 'facility_type',
    'name', 'sport', 'target', 'weekday', 'time', 'period', 'capacity',
    'fee', 'fee_unit', 'homepage', 'walk_minutes', 'stop'))


def _period(row):
    begin, end = row[BEGIN_DE], row[END_DE]
    return ' ~ '.join(filter(None, [DateUtils.iso_date(begin) if begin else '', DateUtils.iso_date(end) if end else '']))


def _walk(row):
    """Nearest of the five ranked stops; the register ranks by distance, not walk time."""
    return nearest_stop_minutes([NumberUtils.to_int(row[column]) for column in WALK])


class ProgramRepository(CsvListRepository):
    """중복을 제거한 강좌 목록."""

    filename = PROGRAM_FILE
    columns = COLUMNS
    key = 'programs'
    label = '프로그램 현황'

    def load(self):
        seen = set()
        records = []
        facilities = set()
        register_rows = 0
        duplicates = 0
        for row in self.read_rows():
            register_rows += 1
            if row in seen:
                duplicates += 1
                continue
            seen.add(row)
            key = facility_key(row[CTPRVN_CD], row[SIGNGU_CD], row[FCLTY_NM], row[FCLTY_ADDR])
            if key is not None:
                facilities.add(key)
            walk = _walk(row)
            record = Program(
                id=f'program-{len(records)}',
                facility=row[FCLTY_NM] or UNKNOWN_FACILITY,
                region=row[CTPRVN_NM] or UNKNOWN_REGION,
                district=row[SIGNGU_NM] or UNKNOWN_DISTRICT,
                address=row[FCLTY_ADDR] or UNKNOWN_ADDRESS,
                phone=row[FCLTY_TEL_NO] or NOT_PROVIDED,
                facility_type=row[INDUTY_NM] or UNKNOWN_FACILITY_TYPE,
                name=row[PROGRM_NM] or '강좌명 미제공',
                # The register's own programme type is free text and blank on a third
                # of the rows; the facility industry code fills in without inventing one.
                sport=row[PROGRM_TY_NM] or row[INDUTY_NM] or UNKNOWN_SPORT,
                target=TextUtils.strip_markup(row[PROGRM_TRGET_NM]) or '대상 미제공',
                weekday=row[WKDAY_NM] or '요일 미제공',
                time=row[TIZN] or '시간 미제공',
                period=_period(row),
                capacity=NumberUtils.to_int(row[RCRIT_CO]),
                fee=NumberUtils.to_int(row[PRC]),
                fee_unit=row[PRC_TY_NM] or '단위 미확인',
                homepage=row[HMPG_URL],
                walk_minutes=round(walk) if walk is not None else None,
                stop=row[STOP_NM] or '',
            )
            records.append(record)
        report = {
            'register_rows': register_rows,
            'programs': len(records),
            'duplicates': duplicates,
            'facilities': len(facilities),
            'source': self.filename,
        }
        return records, report


_repository = ProgramRepository()
WARMUP_TARGET = _repository.warmup_target()


def programs():
    """Every distinct offering in the register, not a leading slice of the file."""
    return _repository.rows()


def load_report():
    """Row accounting shown with the results so the page states its own coverage."""
    return _repository.report()
