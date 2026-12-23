class ReviewError(Exception):
    """Safe application error code; never include provider messages or credentials."""


def error_code(error):
    """로그와 화면에 남길 수 있는 코드. 예상하지 못한 오류의 원문은 숨긴다."""
    return str(error) if isinstance(error, ReviewError) else 'validation_or_internal'
