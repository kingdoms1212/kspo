"""베이스 저장소를 상속한 클래스가 얻는 동작."""
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from .base import DataReader, DataReadError
from .csv_source.reader import CsvReader
from .repository import DataListRepository, DataRepository


class SampleRepository(DataListRepository):
    source = 'sample.csv'
    columns = ('NAME', 'AREA')
    key = 'sample'
    label = '예시'

    def load(self):
        rows = list(self.read_rows())
        return rows, {'rows': len(rows)}


class MemoryReader(DataReader):
    """CSV가 아닌 원본. 저장소를 고치지 않고 바꿔 끼울 수 있어야 한다."""

    def __init__(self):
        self.data, self.generation = [{'NAME': '체육관', 'AREA': '20'}], 1

    def exists(self, source):
        return True

    def has_columns(self, source, columns):
        return set(columns).issubset(self.data[0])

    def rows(self, source, columns):
        return (tuple(row[column] for column in columns) for row in self.data)

    def version(self, source):
        return 'memory', self.generation


class DataRepositoryTests(SimpleTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / SampleRepository.source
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
        self.assertEqual((target.key, target.label, target.source), ('sample', '예시', 'sample.csv'))
        self.assertTrue(target.refresh())
        self.assertTrue(target.is_ready())
        sample.clear()
        self.assertFalse(target.is_ready())

    def test_missing_file_and_changed_columns_are_distinguishable(self):
        sample = SampleRepository()
        self.assertTrue(sample.has_columns())
        self.path.write_text('OTHER\n1\n', encoding='utf-8')
        self.assertTrue(sample.source_exists())
        self.assertFalse(sample.has_columns())
        self.path.unlink()
        self.assertFalse(sample.source_exists())

    def test_load_must_be_implemented(self):
        class Incomplete(DataRepository):
            source = 'sample.csv'
            columns = ()
        with self.assertRaises(TypeError):
            Incomplete()

    def test_warmup_requires_a_key(self):
        class Lazy(SampleRepository):
            key = ''
        with self.assertRaises(ValueError):
            Lazy().warmup_target()

    def test_another_reader_replaces_csv_without_changing_the_repository(self):
        reader = MemoryReader()
        sample = SampleRepository(reader)
        self.assertEqual(sample.rows(), [('체육관', '20')])
        reader.data = []
        self.assertEqual(sample.report(), {'rows': 1})
        reader.generation = 2
        self.assertEqual(sample.report(), {'rows': 0})

    @override_settings(DATA_READER=f'{__name__}.MemoryReader')
    def test_default_reader_comes_from_settings(self):
        self.assertEqual(SampleRepository().rows(), [('체육관', '20')])

    def test_reader_must_implement_every_operation(self):
        with self.assertRaises(TypeError):
            type('Incomplete', (DataReader,), {'exists': lambda self, source: True})()

    def test_undecodable_csv_is_reported_as_a_read_error(self):
        self.path.write_bytes(b'AREA,NAME,ETC\n10,\xff\xfe,x\n')
        with self.assertRaises(DataReadError):
            list(CsvReader().rows('sample.csv', ('NAME',)))
