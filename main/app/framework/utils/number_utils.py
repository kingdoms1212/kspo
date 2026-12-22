"""숫자 변환과 값이 빠진 자료의 산술."""


class NumberUtils:
    @staticmethod
    def to_int(value):
        """원본 문자열을 정수로 바꾼다. 비었거나 숫자가 아니면 None."""
        try:
            return int(float(value)) if value else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def to_whole_number(value):
        """입력 문자열을 0 이상의 정수로 바꾼다. 빈 값은 None, 그 밖에는 ValueError."""
        text = str(value or '').strip().replace(',', '')
        if not text:
            return None
        number = int(text)
        if number < 0:
            raise ValueError('0 이상의 정수가 아닙니다.')
        return number

    @staticmethod
    def sum_known(values):
        """알려진 값만 더한다. 모두 빠졌으면 0이 아니라 None이다."""
        known = [value for value in values if value is not None]
        return sum(known) if known else None

    @staticmethod
    def ratio(numerator, denominator):
        """Only when both are known and the denominator is positive, else None."""
        if denominator is None or denominator <= 0 or numerator is None:
            return None
        return numerator / denominator
