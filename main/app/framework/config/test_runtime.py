"""설정 파일의 실행 중 변경, 우선순위, 오류 처리 회귀 시험."""
import os
import tempfile
from itertools import count
from pathlib import Path
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from .fields import ConfigError, ConfigField, as_number, as_table, load_values
from . import conf
from .runtime import RuntimeConfig

SCHEDULE = {'day': 1, 'hour': 1}
FIELDS = (
    ConfigField('SAMPLE_PAGE_SIZE', 20, as_number(int, 1), 'screen.page_size'),
    ConfigField('SAMPLE_SCHEDULE', SCHEDULE, as_table(SCHEDULE), 'batch.schedule', env=False),
)


class RuntimeConfigTests(SimpleTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'app.toml'
        self.clock = count(1)
        self._write('[screen]\npage_size = 5\n')
        # 확인 간격이 0이면 값을 읽을 때마다 파일을 살핀다.
        self.config = RuntimeConfig(self.path, FIELDS, check_interval=0)

    def _write(self, text):
        self.path.write_text(text, encoding='utf-8')
        changed = self.path.stat().st_mtime_ns + next(self.clock) * 1_000_000
        os.utime(self.path, ns=(changed, changed))

    def test_saved_file_is_applied_without_restart(self):
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 5)
        self._write('[screen]\npage_size = 7\n')
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 7)

    def test_missing_item_uses_the_default(self):
        self.assertEqual(self.config.SAMPLE_SCHEDULE, SCHEDULE)

    def test_environment_then_django_settings_take_precedence(self):
        with patch.dict(os.environ, SAMPLE_PAGE_SIZE='9'):
            config = RuntimeConfig(self.path, FIELDS, check_interval=0)
            self.assertEqual(config.SAMPLE_PAGE_SIZE, 9)
            with override_settings(SAMPLE_PAGE_SIZE=11):
                self.assertEqual(config.SAMPLE_PAGE_SIZE, 11)

    def test_broken_edit_keeps_previous_values_and_recovers(self):
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 5)
        for text in ('[screen\n', '[screen]\npage_size = "many"\n',
                     '[batch.schedule]\nweekday = 1\n'):
            with self.subTest(text=text):
                self._write(text)
                with self.assertLogs('app.framework.config.runtime', level='ERROR'):
                    self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 5)
        self._write('[screen]\npage_size = 8\n')
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 8)

    def test_file_being_replaced_keeps_previous_values(self):
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 5)
        self.path.unlink()
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 5)

    def test_out_of_range_number_is_moved_to_the_limit(self):
        self._write('[screen]\npage_size = 0\n')
        self.assertEqual(self.config.SAMPLE_PAGE_SIZE, 1)

    def test_broken_file_stops_startup(self):
        self._write('[screen]\npage_size = "many"\n')
        with self.assertRaises(ConfigError):
            self.config.load()

    def test_subscriber_hears_only_its_own_change(self):
        listener = Mock()
        self.config.load()
        self.config.subscribe('SAMPLE_SCHEDULE', listener)
        self._write('[screen]\npage_size = 6\n')
        self.config.load()
        listener.assert_not_called()
        self._write('[batch.schedule]\nday = 3\nhour = 4\n')
        self.config.load()
        listener.assert_called_once_with({'day': 3, 'hour': 4})

    def test_unknown_name_is_an_error(self):
        with self.assertRaises(AttributeError):
            self.config.TYPO


class ShippedConfigTests(SimpleTestCase):
    def test_shipped_file_matches_the_code_defaults(self):
        """설정 파일이 없어도 같은 동작을 하도록 두 값을 맞춰 둔다."""
        from app.common.config_schema import FIELDS as SERVICE_FIELDS
        with patch.dict(os.environ, clear=True):
            shipped = load_values(settings.APP_CONFIG_FILE, SERVICE_FIELDS)
        for field in SERVICE_FIELDS:
            with self.subTest(name=field.name):
                self.assertEqual(shipped[field.name], field.default)

    def test_service_values_are_readable(self):
        conf.load()
        self.assertGreater(conf.PAGE_SIZE, 0)
