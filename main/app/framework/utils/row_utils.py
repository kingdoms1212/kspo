"""속성으로 접근하는 목록 행의 필터와 선택지."""


class RowUtils:
    @staticmethod
    def where_equal(rows, **conditions):
        """값이 있는 조건만 모두 같은 행을 남긴다."""
        for name, expected in conditions.items():
            if expected:
                rows = [row for row in rows if getattr(row, name) == expected]
        return rows

    @staticmethod
    def distinct(rows, name, missing=None):
        """한 속성의 고유 값을 정렬해 돌려준다. `missing`은 값 없음 표시라 제외한다."""
        return sorted({value for row in rows if (value := getattr(row, name)) != missing})
