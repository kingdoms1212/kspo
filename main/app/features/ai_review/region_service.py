"""Region analysis and generation-keyed cache, independent of HTTP views."""
import hashlib
import json
import logging
import os
import pickle

from django.conf import settings
from django.core.cache.backends.filebased import FileBasedCache

from app.common.regions import SERVICE_REGION
from app.features.usage.repository import usage_version
from app.features.usage.services import dashboard_data, selected_districts
from app.framework.config import conf
from app.framework.datasource.base import DataGenerationPending
from app.framework.runtime.diagnostics import new_request_id

from .contracts import REGION_TASK, AIRequest
from .errors import error_code
from .factory import create_provider, get_config
from .prompts import REGION_INSTRUCTION
from .schemas import TEXT, TEXT_LIST, valid_text, valid_text_list
from .slots import analysis_slot

logger = logging.getLogger(__name__)

MAX_DISTRICTS = 25
MAX_DISTRICT_LENGTH = 20
CACHE_DIR = '.ai-cache'
# 지침이나 응답 형식을 바꾸면 올려서 이전 분석 결과를 재사용하지 않게 한다.
CACHE_VERSION = 'region-v2'
EVIDENCE_FIELDS = ('facilities', 'courses', 'requests', 'sport_rows', 'period')
LIST_FIELDS = ('features', 'considerations')
RESPONSE_SCHEMA = {
    'type': 'object',
    'properties': {'summary': TEXT, **{field: TEXT_LIST for field in LIST_FIELDS}},
    'required': ['summary', *LIST_FIELDS], 'additionalProperties': False,
}
INVALID_REGION = {'error': '지역 선택을 확인해 주세요.'}, 400
BUSY = {'error': '다른 AI 분석이 진행 중입니다. 잠시 후 다시 시도해 주세요.'}, 429
UNAVAILABLE = {'error': '현황 해석을 가져오지 못했습니다. 잠시 후 다시 시도해 주세요.'}, 503


# [SG003] AI기능 연동 시 예외처리 보완 — 공백·불완전 응답과 손상 캐시를 거부합니다.
def validate_region_result(result):
    if not isinstance(result, dict) or set(result) != set(RESPONSE_SCHEMA['required']):
        raise ValueError('invalid response')
    valid_text(result['summary'])
    for field in LIST_FIELDS:
        valid_text_list(result[field])
    return result


def _generation():
    return usage_version()


def _require_generation(expected):
    """분석하는 동안 자료가 바뀌었으면 그 결과를 쓰지 않는다."""
    if _generation() != expected:
        raise DataGenerationPending('generation changed')


def _cache_key(generation, evidence, config):
    identity = [generation, evidence, config.provider, config.model, config.mode, CACHE_VERSION]
    return hashlib.sha256(json.dumps(identity, sort_keys=True, default=str).encode()).hexdigest()


# [SG003] AI기능 연동 시 예외처리 보완 — 캐시 장애로 정상 분석 결과가 유실되지 않도록 처리합니다.
def _open_cache(key, generation, request_id):
    """캐시와 저장된 결과. 캐시를 열 수 없으면 None으로 두고 분석은 계속한다."""
    cache = None
    try:
        cache = FileBasedCache(str(settings.BASE_DIR / CACHE_DIR), {
            'TIMEOUT': conf.AI_REGION_CACHE_SECONDS,
            'OPTIONS': {'MAX_ENTRIES': conf.AI_REGION_CACHE_ENTRIES}})
        cached = cache.get(key)
        if cached is not None:
            result = validate_region_result(cached['result'])
            _require_generation(generation)
            return cache, result
    except (OSError, ValueError, TypeError, KeyError, EOFError, pickle.UnpicklingError):
        logger.warning('AI_REGION cache_read_failed request_id=%s', request_id)
    return cache, None


def _save(cache, key, payload, request_id):
    if cache is None:
        return
    try:
        cache.set(key, payload)
    except OSError:
        logger.warning('AI_REGION cache_write_failed request_id=%s', request_id)


def analyze_region(district_value):
    districts = selected_districts(district_value)
    if len(districts) > MAX_DISTRICTS or any(len(name) > MAX_DISTRICT_LENGTH for name in districts):
        return INVALID_REGION
    config = get_config()
    region = SERVICE_REGION.display_name
    request_id = new_request_id()
    stage = 'evidence'
    # [SG003] AI기능 연동 시 예외처리 보완 — 키 값 대신 프로세스의 설정 인식 여부만 기록합니다.
    logger.info('AI_REGION start request_id=%s mode=%s provider=%s model=%s key_configured=%s on_render=%s',
                request_id, config.mode, config.provider, config.model,
                config.key_configured,
                os.environ.get('RENDER', '').lower() == 'true')
    try:
        generation = _generation()
        stats = dashboard_data(region, ','.join(districts))
        options = stats.get('region_district_options', {}).get(region, [])
        if any(name not in options for name in districts):
            return INVALID_REGION
        evidence = {'region': region, 'districts': districts,
                    **{field: stats[field] for field in EVIDENCE_FIELDS}}
        key = _cache_key(generation, evidence, config)
        cache, cached_result = _open_cache(key, generation, request_id)
        if cached_result is not None:
            logger.info('AI_REGION cache_hit request_id=%s', request_id)
            return {'result': cached_result, 'cached': True}, 200
        stage = 'api'
        with analysis_slot() as acquired:
            if not acquired:
                return BUSY
            response = create_provider(config).generate(
                AIRequest(REGION_TASK, REGION_INSTRUCTION, evidence, RESPONSE_SCHEMA, request_id))
            stage = 'validation'
            payload = {'result': validate_region_result(response.data), 'cached': False}
            _require_generation(generation)
            _save(cache, key, payload, request_id)
        logger.info('AI_REGION completed request_id=%s', request_id)
        return payload, 200
    # [SG003] AI기능 연동 시 예외처리 보완 — 지역 분석 실패를 안전한 응답과 진단 로그로 처리합니다.
    except Exception as error:
        logger.warning('AI_REGION unavailable request_id=%s stage=%s code=%s error_type=%s',
                       request_id, stage, error_code(error), type(error).__name__)
        return UNAVAILABLE
