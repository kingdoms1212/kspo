import json
import os
import tempfile
import threading
from itertools import count
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from app.framework.datasource.base import DataGenerationPending
from app.framework.datasource.cache import VersionedCache
from app.framework.datasource.csv_source.manifest import MANIFEST_FILE
from app.framework.datasource.csv_source.reader import CsvReader
from app.framework.utils import FileUtils


def tick(path, clock=count(1)):
    """같은 시계 눈금 안에 다시 쓴 파일도 새 버전으로 보이도록 수정시각을 벌린다."""
    stat = Path(path).stat()
    changed = stat.st_mtime_ns + next(clock) * 1_000_000
    os.utime(path, ns=(changed, changed))


class VersionedCacheTests(SimpleTestCase):
    def test_public_refresh_reports_changes_without_exposing_cached_rows(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            self.assertTrue(cache.refresh())
            cache.set_background_refresh(True)
            self.assertFalse(cache.refresh())
            self.csv_path.write_text('new', encoding='utf-8')
            self._write_manifest('two')
            self.assertEqual(cache.get(), 'old')
            self.assertTrue(cache.refresh())
            self.assertEqual(cache.get(), 'new')
            cache.set_background_refresh(False)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.data_dir = Path(self.directory.name)
        self.csv_path = self.data_dir / 'sample.csv'
        self.csv_path.write_text('old', encoding='utf-8')
        self.calls = 0

    def _loader(self):
        self.calls += 1
        return self.csv_path.read_text(encoding='utf-8')

    def _write_manifest(self, generation, with_hash=False):
        stat = self.csv_path.stat()
        manifest = {
            'generation': generation,
            'files': {
                self.csv_path.name: {
                    'mtime_ns': stat.st_mtime_ns,
                    'size': stat.st_size,
                }
            },
        }
        if with_hash:
            manifest['files'][self.csv_path.name]['sha256'] = FileUtils.sha256(self.csv_path)
        (self.data_dir / MANIFEST_FILE).write_text(
            json.dumps(manifest), encoding='utf-8'
        )
        tick(self.data_dir / MANIFEST_FILE)

    def test_same_generation_reuses_memory(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            self.assertEqual(cache.get(), 'old')
            self.assertEqual(cache.get(), 'old')
        self.assertEqual(self.calls, 1)

    def _change_mtime(self):
        stat = self.csv_path.stat()
        os.utime(self.csv_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))

    def test_deployment_mtime_change_reads_same_content_and_hashes_only_once(self):
        self._write_manifest('one', with_hash=True)
        self._change_mtime()
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir), patch(
            'app.framework.datasource.csv_source.generation.FileUtils.sha256', wraps=FileUtils.sha256
        ) as digest:
            self.assertEqual(cache.get(), 'old')
            self.assertEqual(cache.get(), 'old')
            digest.assert_called_once()

    def test_changed_content_with_same_size_is_still_pending(self):
        self._write_manifest('one', with_hash=True)
        self.csv_path.write_text('new', encoding='utf-8')
        self._change_mtime()
        with override_settings(DATA_DIR=self.data_dir):
            with self.assertRaises(DataGenerationPending):
                VersionedCache(CsvReader(), self.csv_path.name, self._loader).get()

    def test_changed_file_after_hash_verification_keeps_old_cache_until_publish(self):
        self._write_manifest('one', with_hash=True)
        self._change_mtime()
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            self.assertEqual(cache.get(), 'old')
            self.csv_path.write_text('new', encoding='utf-8')
            self._change_mtime()
            self.assertEqual(cache.get(), 'old')
            self._write_manifest('two', with_hash=True)
            self.assertEqual(cache.get(), 'new')

    def test_legacy_manifest_does_not_accept_unverified_mtime_change(self):
        self._write_manifest('one')
        self._change_mtime()
        with override_settings(DATA_DIR=self.data_dir):
            with self.assertRaises(DataGenerationPending):
                VersionedCache(CsvReader(), self.csv_path.name, self._loader).get()

    def test_new_generation_reloads_each_process_cache(self):
        self._write_manifest('one')
        first = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        second = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            self.assertEqual(first.get(), 'old')
            self.assertEqual(second.get(), 'old')
            self.csv_path.write_text('new', encoding='utf-8')
            self._write_manifest('two')
            self.assertEqual(first.get(), 'new')
            self.assertEqual(second.get(), 'new')
        self.assertEqual(self.calls, 4)

    def test_file_change_before_manifest_keeps_previous_cache(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            self.assertEqual(cache.get(), 'old')
            self.csv_path.write_text('new', encoding='utf-8')
            self.assertEqual(cache.get(), 'old')
        self.assertEqual(self.calls, 1)

    def test_concurrent_requests_load_new_generation_once(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            cache.get()
            self.csv_path.write_text('new', encoding='utf-8')
            self._write_manifest('two')
            results = []
            threads = [threading.Thread(target=lambda: results.append(cache.get())) for _ in range(5)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(results, ['new'] * 5)
        self.assertEqual(self.calls, 2)

    def test_background_refresh_serves_old_rows_without_waiting_and_swaps_on_success(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        entered, release = threading.Event(), threading.Event()
        with override_settings(DATA_DIR=self.data_dir):
            cache.get()
            cache.background_refresh = True
            self.csv_path.write_text('new', encoding='utf-8')
            self._write_manifest('two')

            def slow_loader():
                entered.set()
                release.wait(3)
                return self._loader()

            cache.loader = slow_loader
            worker = threading.Thread(target=lambda: cache.get(refresh=True))
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                with patch('app.framework.datasource.csv_source.reader.source_version', side_effect=AssertionError('request touched CSV')):
                    self.assertEqual(cache.get(), 'old')
            finally:
                release.set()
                worker.join(3)
            self.assertEqual(cache.get(), 'new')
            self.assertEqual(self.calls, 2)

    def test_failed_background_reload_retains_old_value_and_retries(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            cache.get()
            cache.background_refresh = True
            self.csv_path.write_text('new', encoding='utf-8')
            self._write_manifest('two')
            with patch.object(cache, 'loader', side_effect=ValueError('invalid CSV')):
                with self.assertLogs('app.framework.datasource.cache', level='ERROR'):
                    self.assertEqual(cache.get(refresh=True), 'old')
            self.assertEqual(cache.get(), 'old')
            self.assertEqual(cache.get(refresh=True), 'new')

    def test_generation_changed_during_reload_does_not_publish_partial_value(self):
        self._write_manifest('one')
        cache = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir):
            cache.get()
            self.csv_path.write_text('new', encoding='utf-8')
            self._write_manifest('two')

            def changing_loader():
                self._write_manifest('three')
                return 'partial'

            with patch.object(cache, 'loader', side_effect=changing_loader):
                self.assertEqual(cache.get(refresh=True), 'old')
            self.assertEqual(cache.get(refresh=True), 'new')

    def test_external_manifest_publish_reloads_each_web_worker_without_request(self):
        from app.framework.runtime import csv_warmup
        self._write_manifest('one')
        first = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        second = VersionedCache(CsvReader(), self.csv_path.name, self._loader)
        with override_settings(DATA_DIR=self.data_dir), \
                patch.object(csv_warmup, 'csv_warmup_targets', return_value=(first, second)):
            csv_warmup.warm_csv_caches()
            first.background_refresh = second.background_refresh = True
            self.csv_path.write_text('new', encoding='utf-8')
            # 파일 교체 중에는 이전 세대를 유지한다.
            csv_warmup.warm_csv_caches()
            self.assertEqual(first.get(), 'old')
            self._write_manifest('two')
            csv_warmup.warm_csv_caches()
            self.assertEqual(first.get(), 'new')
            self.assertEqual(second.get(), 'new')
