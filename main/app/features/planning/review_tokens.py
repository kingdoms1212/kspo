"""AI 검토 결과를 검토 당시의 입력에 묶는 서명 토큰."""
import hashlib
import json
from datetime import datetime

from django.core import signing

from app.framework.config import conf

# 이미 발급한 토큰과의 규약이므로 바꾸지 않는다.
SALT = 'plan-ai-review-v1'
TOKEN_LIMIT = 100_000


def fingerprint(form):
    data = {k: v for k, v in form.cleaned_data.items() if k != 'ai_review'}
    data['selected_ids'] = sorted(row.id for row in form.selected)
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


# [SG003] AI기능 연동 시 예외처리 보완 — 서명 결과의 구조·입력 일치 여부를 검증합니다.
def review_from_token(token, form):
    if not token or len(token) > TOKEN_LIMIT:
        raise ValueError('invalid token')
    data = signing.loads(token, salt=SALT, max_age=conf.PLAN_REVIEW_TOKEN_SECONDS)
    if not isinstance(data, dict) or data.get('fingerprint') != fingerprint(form):
        raise ValueError('changed plan')
    result = data.get('review')
    if not isinstance(result, dict) or result.get('status') != 'completed':
        raise ValueError('invalid review')
    result = dict(result)
    result['created'] = datetime.fromisoformat(result['created'])
    return result


def review_token(form, review):
    value = {**review, 'created': review['created'].isoformat()}
    return signing.dumps({'fingerprint': fingerprint(form), 'review': value}, salt=SALT, compress=True)
