"""문자열 정규화."""


class TextUtils:
    @staticmethod
    def normalize(value):
        """Collapse whitespace and case so two spellings of one code or name match."""
        return ' '.join((value or '').split()).casefold()

    @staticmethod
    def compact(value):
        """공백을 모두 없애 지역명처럼 띄어쓰기만 다른 값을 같게 본다."""
        return ''.join(str(value or '').split())

    @staticmethod
    def strip_markup(value):
        """Source text carries literal <br> tags; keep the words, drop the tag."""
        text = value.replace('<br/>', ' ').replace('<br />', ' ').replace('<br>', ' ')
        return ' '.join(text.split())
