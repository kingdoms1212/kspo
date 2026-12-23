import json
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .errors import ReviewError

PLAN_TASK = 'plan_review'
REGION_TASK = 'region_summary'
MAX_RESPONSE_BYTES = 262_144


@dataclass(frozen=True)
class AIRequest:
    task: str
    instruction: str
    evidence: dict
    schema: dict
    request_id: str


@dataclass(frozen=True)
class AIResponse:
    data: dict
    provider: str
    model: str


class AIProvider(ABC):
    """공급자 어댑터의 베이스. 새 공급자는 상속해서 `name`과 `generate`를 정한다."""

    name: str

    def __init__(self, config=None):
        self.config = config

    @abstractmethod
    def generate(self, request: AIRequest) -> AIResponse:
        """실패하면 공급자의 원문 대신 안전한 코드로 ReviewError를 올린다."""

    @staticmethod
    def parse_json(content) -> dict:
        """응답 본문을 JSON 객체로 읽는다. 비었거나 너무 크거나 객체가 아니면 거부한다."""
        if not content or not content.strip():
            raise ReviewError('empty_response')
        if len(content.encode('utf-8')) > MAX_RESPONSE_BYTES:
            raise ReviewError('oversize_response')
        try:
            data = json.loads(content)
        except ValueError:
            raise ReviewError('invalid_json') from None
        if not isinstance(data, dict):
            raise ReviewError('invalid_json')
        return data
