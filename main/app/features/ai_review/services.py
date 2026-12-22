import logging
from datetime import date, datetime
from time import perf_counter

from app.framework.config import conf
from app.framework.runtime.diagnostics import new_request_id

from .contracts import PLAN_TASK, AIRequest
from .errors import ReviewError, error_code
from .factory import DUMMY_MODE, create_provider, get_config
from .prompts import SYSTEM_INSTRUCTION
from .providers.dummy import DUMMY_MODEL
from .schemas import normalize_analysis, response_schema
from .slots import analysis_slot

logger = logging.getLogger(__name__)
CRITERIA_VERSION = '3'
METRICS = ('requests', 'courses', 'facilities')
UNAVAILABLE_MESSAGES = {
    'http_503': 'AI 서비스가 일시적으로 응답할 수 없습니다. 잠시 후 다시 시도해 주세요. 기본 계획서는 그대로 이용할 수 있습니다.',
    'missing_key': 'AI 분석 설정이 준비되지 않았습니다. 기본 계획서는 그대로 이용할 수 있습니다.',
}
UNAVAILABLE_MESSAGE = 'AI 검토 결과를 가져오지 못했습니다. 기본 계획서는 그대로 이용할 수 있습니다. 잠시 후 다시 시도해 주세요.'


def _omit_missing(value):
    if isinstance(value, dict):
        return {key: _omit_missing(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_omit_missing(item) for item in value]
    return value


def build_evidence(plan, selected, statistics):
    """보고서와 같은 통계를 사용하며 원본 전체나 연락처를 전송하지 않습니다."""
    fields = ('name', 'region', 'district', 'sport', 'target', 'start', 'end',
              'capacity', 'fee', 'fee_unit', 'description')
    values = {key: plan.get(key) for key in fields}
    values = {key: value.isoformat() if isinstance(value, (date, datetime)) else value
              for key, value in values.items()}
    evidence = {
        'plan': values,
        'facilities': [dict(name=row.name, address=row.address,
                            type=row.facility_type, state=row.state) for row in selected],
        'statistics': {key: statistics.get(key) for key in METRICS},
        'sport_requests': dict(statistics.get('sports', [])).get(plan['sport']),
    }
    sport = next((row for row in statistics.get('sport_rows', []) if row['name'] == plan['sport']), {})
    evidence.update(selected_sport_statistics={key: sport.get(key) for key in METRICS},
        period=statistics.get('period', []),
        source='sports_voucher_usage: applications and registered courses, not population-wide demand',
        metric_notes='Facility and course counts come from the voucher usage dataset, not a complete facility census. Fees are per-person charges, not an operating budget.')
    if conf.AI_REVIEW_INCLUDE_TRANSIT and selected:
        from app.features.facilities.services import facility_transit
        evidence['transport'] = []
        for row in selected:
            transit = facility_transit(row) or {}
            evidence['transport'].append({'facility': row.name, **{key: transit.get(key) for key in
                ('has_records', 'nearest_metres', 'nearest_minutes', 'reason', 'source')}})
    evidence['available_criteria'] = {
        'population_fit': [],
        'sports_demand': ['sport_requests'] if evidence['sport_requests'] is not None else [],
        'facility_supply': ['selected_sport_statistics'] if sport.get('facilities') is not None else [],
        'facility_fit': ['facilities'] if selected else [],
        'transport_accessibility': ['transport'] if any(row.get('has_records') for row in evidence.get('transport', [])) else [],
        'welfare_need': [], 'budget_feasibility': [],
    }
    evidence['available_criteria'] = {key: refs for key, refs in evidence['available_criteria'].items() if refs}
    return _omit_missing(evidence)


def review_plan(plan, selected, statistics, created):
    config = get_config()
    mode = config.mode
    metadata = {'mode': mode, 'created': created, 'provider': config.provider,
                'model': DUMMY_MODEL if mode == DUMMY_MODE else config.model, 'criteria_version': CRITERIA_VERSION}
    started = perf_counter()
    request_id = new_request_id()
    stage = 'configuration'
    logger.info('AI_REVIEW start request_id=%s mode=%s provider=%s model=%s key_configured=%s timeout=%s',
                request_id, mode, config.provider, metadata['model'], config.key_configured,
                config.timeout)
    try:
        client = create_provider(config)
        with analysis_slot() as acquired:
            if not acquired:
                raise ReviewError('busy')
            stage = 'evidence'
            evidence = build_evidence(plan, selected, statistics)
            logger.info('AI_REVIEW request request_id=%s criteria=%s facilities=%d seconds=%.3f',
                        request_id, ','.join(evidence['available_criteria']), len(selected), perf_counter() - started)
            stage = 'api'
            api_started = perf_counter()
            response = client.generate(AIRequest(PLAN_TASK, SYSTEM_INSTRUCTION, evidence, response_schema(evidence), request_id))
            metadata.update(provider=response.provider, model=response.model)
            logger.info('AI_REVIEW response request_id=%s seconds=%.3f', request_id, perf_counter() - api_started)
            stage = 'validation'
            result = normalize_analysis(response.data, evidence)
            logger.info('AI_REVIEW completed request_id=%s mode=%s scored_count=%s seconds=%.3f',
                        request_id, mode, result.get('scored_count'), perf_counter() - started)
            return {**result, **metadata, 'status': 'completed'}
    # [SG003] AI기능 연동 시 예외처리 보완 — AI 실패 시에도 기본 계획서를 이용할 수 있도록 처리합니다.
    except Exception as error:
        code = error_code(error)
        logger.warning('AI_REVIEW unavailable request_id=%s mode=%s stage=%s code=%s error_type=%s seconds=%.3f',
                       request_id, mode, stage, code, type(error).__name__, perf_counter() - started)
        return {**metadata, 'status': 'unavailable',
                'error_code': code,
                'summary': UNAVAILABLE_MESSAGES.get(code, UNAVAILABLE_MESSAGE)}
