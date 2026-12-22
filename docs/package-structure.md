# 패키지 구성

하나의 Django 앱 `main/app`을 실행 기반, 공통 규칙, 기능으로 나눈다.

```text
app/
  framework/     업무를 모르는 실행 기반. 다른 프로젝트에 옮겨도 쓸 수 있는 코드
    config/      설정 항목 정의(fields.py)와 실행 중 변경 감지(runtime.py)
    datasource/  자료 읽기 계약(DataReader), 메모리 캐시, 저장소 베이스
      csv_source/  CSV 읽기와 manifest 세대 감지 모듈
    runtime/     사전 적재 스레드, 준비 상태, 안내 응답, 진단 로그, 상태 점검
    web/         Excel 응답, HTMX 부분 렌더링, 외부 목록 읽기, 정적 파일
    utils/       DateUtils, FileUtils, NumberUtils, RowUtils, TextUtils
  common/        여러 기능이 함께 쓰는 업무 규칙
    config_schema.py  서비스 설정 항목과 기본값
    regions.py, region_scope.py   지역 프로필과 화면의 지역 선택 정책
    sources.py        원본·서비스 CSV 이름
    charts.py, distributions.py, calculations.py, constants.py, identity.py
  features/      기능별 repository, services, views, urls, tests
    dashboard/   지역 현황 화면
    usage/       이용현황 자료와 집계(대시보드, 설계, AI가 함께 사용)
    planning/    프로그램 설계: forms, matching, review_tokens, reports, snapshots
    programs/    강좌 검색과 비교
    facilities/  시설 조회와 교통 연결
    ai_review/   AI 계약, 공급자, 프로그램 검토, 지역 분석
    batch/       files, extraction, publishing, 예약, 수동 실행, 관리 화면
    policies/, overview/
  bootstrap.py   기능별 적재 대상과 준비 조건을 framework에 연결
```

## 의존 규칙

- 방향은 `features → common → framework`이다. 반대로 import하지 않는다.
- 기능 사이의 참조는 `app/test_architecture.py`의 `FEATURE_DEPENDENCIES`에 적은 것만 허용한다.
- framework가 기능 목록을 알아야 할 때는 settings의 `CSV_WARMUP_TARGETS`, `READINESS_POLICY` 경로로
  `bootstrap.py`를 읽는다. 새 목록을 사전 적재하려면 저장소에 `key`와 `label`을 정하고 `warmup_target()` 결과를 여기에 추가한다.

## 자료 읽기와 저장소

저장소는 `DataReader`(`framework/datasource/base.py`)만 알고, 원본 형식은 읽기 모듈이 맡는다.

```text
ProgramRepository 등 → DataRepository → VersionedCache → DataReader
                                                           └─ CsvReader (csv_source 모듈)
```

다른 원본을 쓰려면 `DataReader`를 상속해 `exists`, `has_columns`, `rows`, `version`을 구현한다.
전체를 바꿀 때는 settings의 `DATA_READER` 경로를, 한 저장소만 바꿀 때는 생성자의 `reader`를 바꾼다.
CSV를 만드는 배치만 `csv_source`를 직접 참조하며, `app/test_architecture.py`가 이를 검사한다.

기능별 저장소는 `DataRepository`를 상속해 자료 이름(`source`), 열, `load()`만 정한다.

```text
DataRepository                자료 하나를 읽어 메모리에 보관
  ├─ DataListRepository       목록과 건수 보고: rows(), report()
  │    ├─ ProgramRepository
  │    └─ FacilityRepository
  ├─ UsageRepository          시군구별 집계
  └─ TransitRepository        시설별 정류장 색인. 필요할 때만 적재
```

화면과 서비스는 `programs()`, `facilities()`처럼 저장소 모듈의 함수로 읽는다. 정책 목록은 CSV가
아니라 외부 사이트를 읽으므로 상속하지 않는다.

## 화면과 그 밖의 상속

| 베이스 | 맡는 일 | 상속하는 곳 |
| --- | --- | --- |
| `framework/web/views.py` `ScreenView` | 전체 화면과 htmx 부분 응답 | 현황, 정책, 개요, 프로그램, 시설 |
| `ExcelExportView` | 건수 한도와 엑셀 응답 | 프로그램, 시설, 시설 교통 |
| `NoStoreView` | 보관 금지, JSON과 오류 응답 | 배치, 지역 분석, 설계 |
| `JsonFormView` | 폼 검증과 항목별 오류 | 시설 후보, 계획서, AI 검토 |
| `common/region_search.py` `RegionListView` | 지역 조건, 선택 목록, 쪽 나누기 | 프로그램, 시설 |
| `ai_review/contracts.py` `AIProvider` | 공급자 계약과 응답 검사 | Gemini, 더미 |
| `batch/data_refresh.py` `RegionStorage` | 배치 결과 반영 방식 | CSV, DB |

`services`의 계산은 기능마다 다르므로 함수로 둔다. 겹치는 절차가 생길 때만 베이스로 올린다.

## 설정

| 항목 | 위치 |
|---|---|
| 값 | `main/config/app.toml` |
| 이름, 기본값, 허용 범위 | `app/common/config_schema.py` |
| 비밀값(API 키, SECRET_KEY) | 환경변수 또는 `.env` |

- 우선순위는 환경변수, `app.toml`, 코드 기본값 순서다.
- 코드에서는 사용할 때마다 `from app.framework.config import conf` 후 `conf.PAGE_SIZE`처럼 읽는다.
  모듈 상수에 담으면 변경이 반영되지 않는다.
- 파일을 저장하면 실행 중인 서버가 다시 읽는다. 배치 예약 일시도 바로 옮겨진다.
  `[startup]` 구역만 재시작이 필요하다.
- 값을 잘못 고치면 오류를 기록하고 직전 값을 유지한다. 잘못된 파일로 새로 기동하면 시작하지 않는다.
- 다른 파일을 쓰려면 환경변수 `APP_CONFIG_FILE`에 경로를 지정한다.

## 유지한 것과 바뀐 것

- URL과 이름, 관리 명령, CSV와 manifest 형식, 서명 결과, localStorage 키는 그대로다.
- 로그 수집 호환을 위해 `app.common.csv_warmup`, `app.runtime.diagnostics` 로그 이름을 유지한다.
  나머지 로그 이름은 새 모듈 경로를 따른다.
- `app/models.py`, `services.py`, `views.py` 등 이전 import 경로를 이어 주던 파일은 삭제했다.
- 배치 직접 실행은 `python -m app.features.batch.seoul_csv_batch`이다.
- 템플릿, 정적 파일, 화면 JavaScript의 구조는 바꾸지 않았다.
