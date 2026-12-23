"""배치 manifest로 CSV의 현재 세대를 확인한다."""
import threading
from pathlib import Path

from django.conf import settings

from app.framework.utils import FileUtils

from ..base import DataGenerationPending
from .manifest import MANIFEST_FILE

_manifest_lock = threading.Lock()
_manifest_cache = {}
_content_lock = threading.Lock()
_content_cache = {}


def _content_matches(path, signature, expected):
    """Deployment may change mtimes; verify bytes once per local file version."""
    digest = expected.get('sha256')
    if not digest or signature[1] != expected.get('size'):
        return False
    key = str(path.resolve())
    with _content_lock:
        cached = _content_cache.get(key)
        if not cached or cached[0] != signature:
            actual = FileUtils.sha256(path)
            if FileUtils.signature(path) != signature:
                return False  # A batch replaced the file while it was hashed.
            cached = signature, actual
            _content_cache[key] = cached
        return cached[1] == digest


def _manifest(data_dir):
    """작은 manifest가 바뀐 경우에만 JSON을 다시 읽는다."""
    path = Path(data_dir) / MANIFEST_FILE
    signature = FileUtils.signature(path)
    key = str(path.resolve())
    cached = _manifest_cache.get(key)
    if cached and cached[0] == signature:
        return cached[1]

    with _manifest_lock:
        cached = _manifest_cache.get(key)
        if cached and cached[0] == signature:
            return cached[1]
        manifest = FileUtils.read_json(path)
        if not manifest.get('generation') or not isinstance(manifest.get('files'), dict):
            raise ValueError('배치 manifest 형식이 올바르지 않습니다.')
        _manifest_cache[key] = (signature, manifest)
        return manifest


def source_version(filename):
    """현재 프로세스가 사용할 CSV 세대를 반환한다."""
    data_dir = Path(settings.DATA_DIR)
    path = data_dir / filename
    manifest_path = data_dir / MANIFEST_FILE

    # 테스트나 최초 설치처럼 manifest가 없으면 파일 자체 변경을 감지한다.
    if not manifest_path.exists():
        if not path.exists():
            return 'missing',
        return 'file', *FileUtils.signature(path)

    manifest = _manifest(data_dir)
    expected = manifest['files'].get(filename)
    if not expected:
        raise DataGenerationPending(f'manifest에 파일 정보가 없습니다: {filename}')
    current = FileUtils.signature(path)
    recorded = expected.get('mtime_ns'), expected.get('size')
    if current != recorded and not _content_matches(path, current, expected):
        raise DataGenerationPending(f'CSV 교체가 진행 중입니다: {filename}')
    return 'manifest', manifest['generation']
