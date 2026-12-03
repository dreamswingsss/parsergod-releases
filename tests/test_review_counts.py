import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app.api import Api
from app.base import LeadBase
from app.excel import write_xlsx
from app.job import Job, Params, Task
from app.merge import read_xlsx
from app.records import parse_doc
from app.selftest import SAMPLE_DOC
from app.yandex import org_to_record

class ReviewCountTests(TestCase):
    def job(self, **kw):
        job = Job()
        job.params = Params(tasks=[Task({'name': 'Москва', 'code': 'moscow', 'domain': 'ru'}, 'стоматология')], fields=['name'], limit=None, **kw)
        return job

    def record(self, count):
        doc = copy.deepcopy(SAMPLE_DOC)
        doc['result']['items'][0]['reviews']['general_review_count'] = count
        return parse_doc(doc)

    def test_counts_stay_separate_when_yandex_enriches_2gis(self):
        job = self.job(source='both')
        job._accept(self.record(10))
        row = org_to_record({'id': '12345678', 'title': 'Кофейня «Тест»', 'ratingData': {'reviewCount': 3, 'ratingCount': 100}})
        row['yandex'] = row['url']
        job._absorb(0, row)
        self.assertEqual((job.rows[0]['reviews_2gis'], job.rows[0]['reviews_yandex']), (10, 3))
        self.assertEqual(job.rows[0]['reviews'], 10)
        self.assertIn(0, job._updated)
        row['reviews_yandex'] = 0
        job._absorb(0, row)
        self.assertEqual(job.rows[0]['reviews_yandex'], 0)

    def test_yandex_ratings_are_not_text_reviews(self):
        for value, expected in [(None, None), (0, 0), ('26', 26), (-1, None), (True, None), ('x', None)]:
            with self.subTest(value=value):
                row = org_to_record({'ratingData': {'reviewCount': value, 'ratingCount': 100}})
                self.assertEqual(row['reviews_yandex'], expected)
        self.assertIsNone(org_to_record({'ratingData': {'ratingCount': 100}})['reviews_yandex'])

    def test_review_filter_boundary_and_missing_data(self):
        for count, expected in [(39, 0), (40, 1), (41, 1), (None, 0)]:
            with self.subTest(count=count):
                job = self.job(source='both', filter_by_reviews=True, min_reviews=40)
                row = self.record(count)
                row['reviews_yandex'] = 999
                job._accept(row)
                self.assertEqual(len(job.rows), expected)
        job = self.job(filter_by_reviews=True, min_reviews=0)
        job._accept(self.record(0))
        self.assertEqual(len(job.rows), 1)
        job = self.job(filter_by_reviews=False, min_reviews=40)
        job._accept(self.record(1))
        self.assertEqual(len(job.rows), 1)

    def test_counts_survive_leads_batches_and_excel(self):
        row = self.record(10)
        row['reviews_yandex'] = 0
        with TemporaryDirectory() as temp:
            base = LeadBase(Path(temp) / 'leads.db')
            lead = base.add(row)
            self.assertEqual(lead['reviews_2gis'], 10)
            self.assertEqual(lead['reviews_yandex'], 0)
            bid = base.batch_create('Test', 'both', {})
            base.batch_sync(bid, [row])
            self.assertEqual(base.batch_items(bid)[0]['reviews_yandex'], 0)
            path = Path(temp) / 'counts.xlsx'
            write_xlsx(str(path), [row], ['name', 'reviews_2gis', 'reviews_yandex'])
            saved = read_xlsx(path)[0]
            self.assertEqual((saved['reviews_2gis'], saved['reviews_yandex']), (10, 0))
            base.close()

    def test_settings_add_new_columns_once(self):
        settings = {'fields': ['name'], 'seen_max': True, 'seen_site_kind': True}
        with patch('app.api.save_settings') as save:
            for _ in range(2):
                fields = Api._fields_with_new(settings)
            self.assertIn('reviews_2gis', fields)
            self.assertIn('reviews_yandex', fields)
            self.assertEqual(save.call_count, 1)

    def test_api_rejects_bad_threshold_and_ignores_disabled_value(self):
        app = Api.__new__(Api)
        app._settings = {}
        app._job = type('FakeJob', (), {'start': lambda _, params: setattr(app, 'captured', params)})()
        app._resolve_city = lambda _: {'name': 'Москва', 'code': 'moscow', 'domain': 'ru', 'key': 'moscow'}
        app._start_batch = lambda *args: None
        payload = {'cities': ['moscow'], 'queries': ['стоматология'], 'fields': ['name'], 'output_dir': '.', 'filter_by_reviews': True}
        with patch('app.api.save_settings'):
            for value in ('-1', '3.5', '', 'abc', True):
                self.assertFalse(app.start(dict(payload, min_reviews=value))['ok'])
            self.assertTrue(app.start(dict(payload, min_reviews='26'))['ok'])
            self.assertEqual(app.captured.min_reviews, 26)
            self.assertTrue(app.start(dict(payload, filter_by_reviews=False, min_reviews='abc'))['ok'])
            self.assertFalse(app.captured.filter_by_reviews)

    def test_recheck_reads_full_yandex_card_when_search_only_has_ratings(self):
        from types import SimpleNamespace
        job = self.job(source='both')
        job._accept(self.record(10))
        row = job.rows[0]
        org = {'id': '12345678', 'title': row['name'], 'address': row['address'],
               'ratingData': {'ratingCount': 100}}
        full = org_to_record(dict(org, ratingData={'reviewCount': 3}))
        with patch('app.yandex.YandexSearch') as search, patch('app.job.time.sleep'):
            search.return_value.lookup.return_value = [org]
            search.return_value.enrich.return_value = full
            job._check_yandex(job.params, SimpleNamespace(headless=False))
            search.return_value.enrich.assert_called_once()
        self.assertEqual(len(job.rows), 1)
        self.assertEqual((row['reviews_2gis'], row['reviews_yandex']), (10, 3))
        self.assertIn('/maps/org/12345678/', row['yandex'])

    def test_export_rechecks_threshold_even_if_rows_were_injected(self):
        job = self.job(source='both', filter_by_reviews=True, min_reviews=20)
        job.rows = [self.record(1), self.record(20), self.record(None)]
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'filtered.xlsx'
            job.params.fields = ['name', 'reviews_2gis']
            job._save(job.params, str(path))
            saved = read_xlsx(path)
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]['reviews_2gis'], 20)

    def test_failed_review_load_is_unknown_not_zero(self):
        from app import reviews
        with patch('app.reviews._download', side_effect=reviews.Unavailable('unavailable')):
            result = reviews.collect({'url': 'https://2gis.ru/moscow/firm/70000001022723330'})
        self.assertIsNone(result['sources'][0]['count'])
        self.assertTrue(result['sources'][0]['error'])

    def test_ui_keeps_filter_after_folder_selection(self):
        import shutil
        import subprocess
        node = shutil.which('node')
        if not node:
            self.skipTest('Node is needed for UI event regression test')
        subprocess.run([node, 'tests/test_ui_filters.cjs'], check=True, capture_output=True, text=True)
