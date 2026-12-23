"""화면과 배치가 함께 사용하는 원본 CSV 정의.

CSV 열 구성과 지역별 파일명 규칙을 여기서 한 번만 정한다. 배치가 생성하는
파일명과 화면이 읽는 파일명이 서로 달라지지 않는다.
"""
from dataclasses import dataclass
from pathlib import Path

from .regions import RegionProfile, get_region_profile

DEFAULT_REGION_PROFILE = get_region_profile("seoul")


@dataclass(frozen=True)
class SourceSpec:
    key: str
    filename: str
    province_code_column: str
    province_name_column: str
    district_code_column: str
    district_name_column: str

    def final_filename_for(self, profile: RegionProfile) -> str:
        return f"{Path(self.filename).stem}_{profile.output_suffix}.csv"

    @property
    def final_filename(self) -> str:
        """기존 호출부 호환을 위해 기본 서울 파일명을 반환한다."""
        return self.final_filename_for(DEFAULT_REGION_PROFILE)


SOURCE_SPECS = (
    SourceSpec(
        "programs", "public_sports_program.csv",
        "CTPRVN_CD", "CTPRVN_NM", "SIGNGU_CD", "SIGNGU_NM",
    ),
    SourceSpec(
        "usage", "sports_voucher_usage.csv",
        "CTPRVN_CD", "CTPRVN_NM", "SIGNGU_CD", "SIGNGU_NM",
    ),
    SourceSpec(
        "facilities", "sports_facility_status.csv",
        "CTPRVN_CD", "CTPRVN_NM", "SIGNGU_CD", "SIGNGU_NM",
    ),
    SourceSpec(
        "transit",
        "facility_transit.csv",
        "ALSFC_CTPRVN_CD",
        "ALSFC_CTPRVN_NM",
        "ALSFC_SIGNGU_CD",
        "ALSFC_SIGNGU_NM",
    ),
)

PROGRAM, USAGE, FACILITY, TRANSIT = SOURCE_SPECS
