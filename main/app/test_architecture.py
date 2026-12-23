"""framework <- common <- features 의존 방향을 지킨다."""
import ast
from pathlib import Path

from django.test import SimpleTestCase

APP_ROOT = Path(__file__).resolve().parent
FORBIDDEN = {
    'framework': ('app.common', 'app.features', 'app.bootstrap'),
    'common': ('app.features', 'app.bootstrap'),
    'features': ('app.bootstrap',),
}
# 기능 사이에 허용한 참조. 새 참조는 순환이 생기지 않는지 확인하고 추가한다.
FEATURE_DEPENDENCIES = {
    'dashboard': {'planning', 'usage', 'ai_review'},
    'planning': {'usage', 'facilities', 'ai_review'},
    'ai_review': {'usage', 'facilities'},
}


def _imports(path):
    """상대 경로도 app으로 시작하는 전체 이름으로 바꾼다."""
    package = ('app', *path.relative_to(APP_ROOT).parent.parts)
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else ()
            module = '.'.join((*base, *filter(None, [node.module])))
            yield from (f'{module}.{alias.name}' for alias in node.names)


def _sources(folder):
    return (path for path in folder.rglob('*.py') if not path.name.startswith('test'))


class ArchitectureTests(SimpleTestCase):
    def test_lower_layers_do_not_import_upper_layers(self):
        for layer, forbidden in FORBIDDEN.items():
            for path in _sources(APP_ROOT / layer):
                for name in _imports(path):
                    with self.subTest(path=path.name, imported=name):
                        self.assertFalse(name.startswith(forbidden))

    def test_features_only_use_declared_features(self):
        for path in _sources(APP_ROOT / 'features'):
            owner = path.relative_to(APP_ROOT / 'features').parts[0]
            for name in _imports(path):
                parts = name.split('.')
                if parts[:2] != ['app', 'features'] or parts[2] == owner:
                    continue
                with self.subTest(feature=owner, imported=name):
                    self.assertIn(parts[2], FEATURE_DEPENDENCIES.get(owner, set()))

    def test_only_batch_knows_the_csv_module(self):
        """화면과 저장소는 DataReader만 안다. 배치는 CSV를 만드는 쪽이라 예외다."""
        module = 'app.framework.datasource.csv_source'
        allowed = (APP_ROOT / 'features' / 'batch', APP_ROOT / 'framework' / 'datasource' / 'csv_source')
        for path in _sources(APP_ROOT):
            if any(folder in path.parents for folder in allowed):
                continue
            for name in _imports(path):
                with self.subTest(path=path.name, imported=name):
                    self.assertFalse(name.startswith(module))
