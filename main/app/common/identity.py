"""서로 다른 자료에서 같은 시설을 찾는 식별 규칙."""
from app.framework.utils import TextUtils


def facility_key(ctprvn_cd, signgu_cd, name, address):
    """Shared facility identity: administrative codes plus name and road address.

    Returns None unless every part is present, so a partial record is reported
    as unlinked instead of being joined on a facility name alone.
    """
    key = tuple(TextUtils.normalize(value) for value in (ctprvn_cd, signgu_cd, name, address))
    return key if all(key) else None
