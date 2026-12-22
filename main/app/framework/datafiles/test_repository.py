"""베이스 저장소를 상속한 클래스가 얻는 동작."""
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from .repository import CsvListRepository, CsvRepository


class SampleRepository(CsvListRepository):
    filename = 'sample.csv'
    columns = ('NAME', 'AREA')
    key = 'sample'
    label = '예시'

    def load(self):
        rows = list(self.read_rows())
        return rows, {'rows': len(rows)}


class CsvRepositoryTests(SimpleTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / SampleRepository.filename
        self.enterContext(override_settings(DATA_DIR=directory.name))
        self.path.write_text('AREA,NAME,ETC\n10,수영장,x\n', encoding='utf-8')

    def test_subclass_only_declares_file_columns_and_load(self):
        sample = SampleRepository()
        self.assertEqual(sample.rows(), [('수영장', '10')])
        self.assertEqual(sample.report(), {'rows': 1})
        self.assertIs(sample.rows(), sample.rows())

    def test_instances_do_not_share_cached_rows(self):
        first, second = SampleRepository(), SampleRepository()
        first.rows()
        self.assertFalse(second.warmup_target().is_ready())

    def test_warmup_target_controls_the_same_cache(self):
        sample = SampleRepository()
        target = sample.warmup_target()
        self.assertEqual((target.key, target.label, target.filename), ('sample', '예시', 'sample.csv'))
        self.assertTrue(target.refresh())
        self.assertTrue(target.is_ready())
        sample.clear()
        self.assertFalse(target.is_ready())

    def test_missing_file_and_changed_columns_are_distinguishable(self):
        sample = SampleRepository()
        self.assertTrue(sample.has_columns())
        self.path.write_text('OTHER\n1\n', encoding='utf-8')
        self.assertTrue(sample.file_exists())
        self.assertFalse(sample.has_columns())
        self.path.unlink()
        self.assertFalse(sample.file_exists())

    def test_load_must_be_implemented(self):
        class Incomplete(CsvRepository):
            filename = 'sample.csv'
            columns = ()
        with self.assertRaises(TypeError):
            Incomplete()

    def test_warmup_requires_a_key(self):
        class Lazy(SampleRepository):
            key = ''
        with self.assertRaises(ValueError):
            Lazy().warmup_target()
