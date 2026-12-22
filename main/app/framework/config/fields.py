"""설정 항목 정의와 값 변환. Django settings를 읽지 않아 settings.py도 사용한다."""
import os
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_MISSING = object()


class ConfigError(ValueError):
    """설정 파일이나 환경변수의 값이 올바르지 않다."""


@dataclass(frozen=True)
class ConfigField:
    """`name`은 코드와 환경변수에서 쓰는 이름, `path`는 TOML의 `구역.항목`이다."""

    name: str
    default: Any
    convert: Callable[[Any], Any]
    path: str | None = None
    env: bool = True
    # 빈 환경변수를 '지정하지 않음'으로 볼 항목. 나머지는 빈 값도 값으로 다룬다.
    blank_is_unset: bool = False


def as_text(value):
    return str(value).strip()


def as_key(value):
    """대소문자를 가리지 않는 선택값."""
    return str(value).strip().lower()


def as_bool(value):
    return value if isinstance(value, bool) else str(value).strip().lower() == 'true'


def as_number(kind, minimum=None, maximum=None):
    """범위를 벗어난 값은 오류 대신 가까운 한계로 맞춘다."""
    def convert(value):
        number = kind(value)
        if minimum is not None:
            number = max(minimum, number)
        return number if maximum is None else min(maximum, number)
    return convert


def as_table(defaults):
    """일부 항목만 적은 TOML 표를 기본값과 합친다. 모르는 항목은 오타로 본다."""
    def convert(value):
        unknown = set(value) - set(defaults)
        if unknown:
            raise ValueError(f'알 수 없는 항목: {", ".join(sorted(unknown))}')
        return {key: type(default)(value.get(key, default)) for key, default in defaults.items()}
    return convert


def _lookup(document, path):
    for part in path.split('.'):
        if not isinstance(document, dict) or part not in document:
            return _MISSING
        document = document[part]
    return document


def _raw_value(field, document, environ):
    """우선순위: 환경변수 > 설정 파일 > 코드 기본값."""
    if field.env and field.name in environ:
        value = environ[field.name]
        if value.strip() or not field.blank_is_unset:
            return value
    return _MISSING if field.path is None else _lookup(document, field.path)


def load_values(path, fields, environ=None):
    """설정 파일을 읽어 `{이름: 값}`을 만든다. 파일이 없으면 기본값을 쓴다."""
    environ = os.environ if environ is None else environ
    try:
        document = tomllib.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        document = {}
    except (tomllib.TOMLDecodeError, UnicodeError) as error:
        raise ConfigError(f'설정 파일을 읽을 수 없습니다: {path}: {error}') from error
    values = {}
    for field in fields:
        raw = _raw_value(field, document, environ)
        try:
            values[field.name] = field.default if raw is _MISSING else field.convert(raw)
        except (TypeError, ValueError, AttributeError) as error:
            raise ConfigError(f'{field.name} 설정이 올바르지 않습니다: {error}') from error
    return values
