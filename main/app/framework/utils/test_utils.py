"""여러 기능이 함께 쓰는 유틸의 경계값."""
import tempfile
from pathlib import Path
from types import SimpleNamespace

from django.test import SimpleTestCase

from . import DateUtils, FileUtils, NumberUtils, RowUtils


class UtilityTests(SimpleTestCase):
    def test_json_write_leaves_no_part_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            FileUtils.write_json_atomic(path, {'이름': '값'})
            self.assertEqual(FileUtils.read_json(path), {'이름': '값'})
            self.assertEqual([item.name for item in Path(directory).iterdir()], ['state.json'])

    def test_ratio_needs_a_known_positive_denominator(self):
        self.assertEqual(NumberUtils.ratio(5, 2), 2.5)
        for numerator, denominator in ((5, 0), (5, None), (None, 5), (5, -1)):
            with self.subTest(numerator=numerator, denominator=denominator):
                self.assertIsNone(NumberUtils.ratio(numerator, denominator))

    def test_display_datetime_accepts_missing_values(self):
        self.assertEqual(DateUtils.display_datetime('2026-10-01T02:03:04'), '2026-10-01 02:03:04')
        self.assertEqual(DateUtils.display_datetime(None), '-')

    def test_blank_filters_do_not_restrict_rows(self):
        rows = [SimpleNamespace(region='서울'), SimpleNamespace(region='부산')]
        self.assertEqual(RowUtils.where_equal(rows, region=''), rows)
        self.assertEqual(RowUtils.where_equal(rows, region='부산'), rows[1:])
