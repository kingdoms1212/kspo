CRITERIA = {
    'population_fit': '인구·대상 적합성', 'sports_demand': '종목 수요',
    'facility_supply': '시설 공급', 'facility_fit': '시설 적합성',
    'transport_accessibility': '대중교통 접근성', 'welfare_need': '체육복지 필요성',
    'budget_feasibility': '예산·규모 적정성',
}
MAX_TEXT_LENGTH = 2000
MAX_LIST_ITEMS = 8
MAX_SCORE = 100
UNSCORED = '판단 자료 부족'
# 종합 점수의 하한과 등급. 높은 등급부터 비교한다.
GRADES = ((80, '매우 적합'), (60, '적합'), (40, '검토 필요'), (0, '부적합'))
LIST_FIELDS = ('strengths', 'risks', 'recommendations', 'limitations')
TEXT = {'type': 'string', 'minLength': 1, 'maxLength': MAX_TEXT_LENGTH}
TEXT_LIST = {'type': 'array', 'items': TEXT, 'maxItems': MAX_LIST_ITEMS}
EVALUATION = {'type': 'object', 'properties': {
    'score': {'type': ['integer', 'null'], 'minimum': 0, 'maximum': MAX_SCORE},
    'reason': TEXT, 'evidence_keys': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': MAX_LIST_ITEMS},
}, 'required': ['score', 'reason', 'evidence_keys'], 'additionalProperties': False}
RESPONSE_SCHEMA = {'type': 'object', 'properties': {
    'summary': TEXT,
    'evaluations': {'type': 'object', 'properties': {key: EVALUATION for key in CRITERIA},
                    'required': list(CRITERIA), 'additionalProperties': False},
    **{key: TEXT_LIST for key in LIST_FIELDS},
}, 'required': ['summary', 'evaluations', *LIST_FIELDS],
    'additionalProperties': False}


def response_schema(evidence):
    keys = [key for key in CRITERIA if evidence['available_criteria'].get(key)]
    return {**RESPONSE_SCHEMA, 'properties': {**RESPONSE_SCHEMA['properties'],
        'evaluations': {'type': 'object', 'properties': {key: EVALUATION for key in keys},
                        'required': keys, 'additionalProperties': False}}}


def valid_text(value):
    """응답 문장을 그대로 돌려준다. 비었거나 너무 길면 ValueError."""
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT_LENGTH:
        raise ValueError('invalid_text')
    return value


def valid_text_list(values):
    if not isinstance(values, list) or len(values) > MAX_LIST_ITEMS:
        raise ValueError('invalid_list')
    return [valid_text(value) for value in values]


def _grade(score):
    if score is None:
        return UNSCORED
    return next(name for minimum, name in GRADES if score >= minimum)


def normalize_analysis(data, evidence):
    if not isinstance(data, dict) or set(data) != set(RESPONSE_SCHEMA['required']):
        raise ValueError('invalid_fields')
    evaluations = data['evaluations']
    if not isinstance(evaluations, dict) or set(evaluations) != set(evidence['available_criteria']):
        raise ValueError('invalid_criteria')
    result = {'summary': valid_text(data['summary']), 'findings': []}
    scores = []
    for key, title in CRITERIA.items():
        if key not in evidence['available_criteria']:
            continue
        item = evaluations[key]
        if not isinstance(item, dict) or set(item) != {'score', 'reason', 'evidence_keys'}:
            raise ValueError('invalid_evaluation')
        # [SG003] AI기능 연동 시 예외처리 보완 — 미채점 항목도 설명 형식을 검증합니다.
        reason = valid_text(item['reason'])
        score, refs = item['score'], item['evidence_keys']
        if score is not None and (type(score) is not int or not 0 <= score <= MAX_SCORE):
            raise ValueError('invalid_score')
        allowed = evidence['available_criteria'][key]
        if not isinstance(refs, list) or len(refs) > MAX_LIST_ITEMS or any(not isinstance(r, str) or r not in allowed for r in refs):
            raise ValueError('invalid_evidence')
        if score is not None and (not allowed or not refs):
            raise ValueError('unsupported_score')
        if score is None:
            continue
        scores.append(score)
        result['findings'].append({'title': title, 'score': score,
            'status': f'{score}점',
            'comment': reason, 'evidence_keys': refs})
    for key in LIST_FIELDS:
        result['suggestions' if key == 'recommendations' else key] = valid_text_list(data[key])
    overall = int(sum(scores) / len(scores) + .5) if scores else None
    result.update(overall_score=overall, scored_count=len(scores), criterion_count=len(evidence['available_criteria']),
        grade=_grade(overall))
    return result
