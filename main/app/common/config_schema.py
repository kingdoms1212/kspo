"""서비스가 사용하는 설정 항목. 값은 main/config/app.toml 또는 환경변수에서 바꾼다.

settings.py가 기동 항목을 여기서 읽으므로 이 모듈에서 Django settings를 사용하지 않는다.
"""
from app.framework.config.fields import (
    ConfigField, as_bool, as_key, as_number, as_table, as_text,
)

# 파일을 고친 뒤 서버를 다시 시작해야 반영되는 항목. settings.py가 값을 고정한다.
STARTUP_FIELDS = (
    ConfigField('BATCH_REGION_KEY', 'seoul', as_key, 'startup.region_key'),
    ConfigField('BATCH_SCHEDULER_ENABLED', True, as_bool, 'startup.scheduler_enabled'),
    ConfigField('CSV_WARMUP_ENABLED', True, as_bool, 'startup.csv_warmup_enabled'),
)

_BATCH_SCHEDULE = {'day': 1, 'hour': 1, 'minute': 0}
_POLICY_SOURCE = {
    'name': '문화체육관광부 체육정책',
    'base_url': 'https://www.mcst.go.kr/site/s_policy/dept/',
    'list_path': 'deptList.jsp?pType=07',
    'table_class': 'board',
    'cell_class': 'tit_wrap',
    'limit': 10,
    'timeout': 6,
    'cache_seconds': 900,
    'retry_seconds': 60,
    'max_bytes': 2_000_000,
    'user_agent': 'SPORT-INSIGHT/1.0 (public policy listing reader)',
}
_AI_TIMEOUT = as_number(float, 1, 60)

# 파일을 저장하면 실행 중인 서버에 바로 반영되는 항목.
RUNTIME_FIELDS = (
    # 배치
    ConfigField('BATCH_STORAGE_MODE', 'csv', as_key, 'batch.storage_mode'),
    ConfigField('BATCH_DB_WRITER', '', as_text, 'batch.db_writer'),
    ConfigField('BATCH_LOG_LINES', 120, as_number(int, 1), 'batch.log_lines'),
    ConfigField('BATCH_SCHEDULE', _BATCH_SCHEDULE, as_table(_BATCH_SCHEDULE),
                'batch.schedule', env=False),
    # CSV 적재와 진단
    ConfigField('CSV_REFRESH_INTERVAL_SECONDS', 5.0, as_number(float), 'csv.refresh_interval_seconds'),
    ConfigField('CSV_READY_TIMEOUT_SECONDS', 120.0, as_number(float), 'csv.ready_timeout_seconds'),
    ConfigField('CSV_RETRY_AFTER_SECONDS', 3, as_number(int, 1), 'csv.retry_after_seconds'),
    ConfigField('CSV_DIAGNOSTICS_ENABLED', True, as_bool, 'csv.diagnostics_enabled'),
    # 화면
    ConfigField('PAGE_SIZE', 20, as_number(int, 1), 'screen.page_size'),
    ConfigField('EXPORT_ROW_LIMIT', 50_000, as_number(int, 1), 'screen.export_row_limit'),
    ConfigField('PROGRAM_REGION_FILTER_MODE', 'fixed', as_key, 'screen.program_region_filter_mode'),
    ConfigField('FACILITY_REGION_FILTER_MODE', 'fixed', as_key, 'screen.facility_region_filter_mode'),
    # 프로그램 설계
    ConfigField('PLAN_FACILITY_TOKEN_SECONDS', 7200, as_number(int, 1), 'planning.facility_token_seconds'),
    ConfigField('PLAN_REVIEW_TOKEN_SECONDS', 3600, as_number(int, 1), 'planning.review_token_seconds'),
    # 정책 목록
    ConfigField('POLICY_SOURCE', _POLICY_SOURCE, as_table(_POLICY_SOURCE), 'policy', env=False),
    # AI. 새 이름이 비어 있으면 아래의 이전 이름을 사용한다(ai_review/factory.py).
    ConfigField('AI_MODE', '', as_key, 'ai.mode', blank_is_unset=True),
    ConfigField('AI_PROVIDER', '', as_key, 'ai.provider', blank_is_unset=True),
    ConfigField('AI_MODEL', '', as_text, 'ai.model', blank_is_unset=True),
    ConfigField('AI_TIMEOUT_SECONDS', None, _AI_TIMEOUT, 'ai.timeout_seconds', blank_is_unset=True),
    ConfigField('AI_MAX_RETRIES', 10, as_number(int, 0, 10), 'ai.max_retries'),
    ConfigField('AI_MAX_OUTPUT_TOKENS', 4096, as_number(int, 1), 'ai.max_output_tokens'),
    ConfigField('AI_REVIEW_INCLUDE_TRANSIT', False, as_bool, 'ai.include_transit'),
    ConfigField('AI_REGION_CACHE_SECONDS', 86_400, as_number(int, 0), 'ai.region_cache_seconds'),
    ConfigField('AI_REGION_CACHE_ENTRIES', 200, as_number(int, 1), 'ai.region_cache_entries'),
    ConfigField('AI_REVIEW_MODE', 'gemini', str),
    ConfigField('GEMINI_MODEL', 'gemini-3.1-flash-lite', str),
    ConfigField('GEMINI_TIMEOUT_SECONDS', 25.0, _AI_TIMEOUT),
)

FIELDS = STARTUP_FIELDS + RUNTIME_FIELDS
