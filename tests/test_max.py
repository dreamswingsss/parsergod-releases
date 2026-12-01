import copy
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.records import parse_doc, site_kind
from app.selftest import SAMPLE_DOC
from app.excel import write_xlsx
from app.yandex import org_to_record
from app.api import Api
from parser_2gis.writer.filters import extract_features

class MaxTests(unittest.TestCase):
    def doc(self, contacts):
        doc = copy.deepcopy(SAMPLE_DOC)
        doc['result']['items'][0]['contact_groups'] = [{'contacts': contacts}]
        return doc

    def test_explicit_and_redirect_duplicates(self):
        url = 'https://max.ru/u/example?start=abc'
        doc = self.doc([{'type': 'max', 'value': url}, {'type': 'max', 'value': url, 'url': 'https://link.2gis.ru/a?' + url}])
        row = parse_doc(doc)
        self.assertEqual(row['max'], url)
        self.assertEqual(row['site_kind'], 'Только соцсети')
        self.assertTrue(extract_features(doc).has_social)

    def test_website_and_unknown_type(self):
        for kind in ('website', 'messenger', 'MAX'):
            doc = self.doc([{'type': kind, 'value': 'max.ru/u/example'}])
            row = parse_doc(doc)
            self.assertEqual(row['max'], 'https://max.ru/u/example')
            self.assertIsNone(row['website'])
            self.assertTrue(extract_features(doc).has_social)
        row = parse_doc(self.doc([{'type': 'website', 'value': 'https://notmax.ru/page'}]))
        self.assertIsNone(row['max'])

    def test_yandex(self):
        for data in ({'socialLinks': [{'type': 'max', 'href': 'https://max.ru/u/example'}]}, {'urls': ['https://max.ru/u/example']}):
            row = org_to_record({'title': 'Test', **data})
            self.assertEqual(row['max'], 'https://max.ru/u/example')
            self.assertEqual(site_kind(row), 'Только соцсети')

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'max.xlsx')
            write_xlsx(path, [{'name': 'Test', 'max': 'https://max.ru/u/example'}], ['name', 'max'])
            with zipfile.ZipFile(path) as book:
                self.assertIn(b'MAX', book.read('xl/sharedStrings.xml'))
                self.assertIn(b'https://max.ru/u/example', book.read('xl/worksheets/_rels/sheet1.xml.rels'))

    def test_settings_migration(self):
        settings = {'fields': ['name'], 'seen_site_kind': True, 'seen_review_counts': True}
        with patch('app.api.save_settings') as save:
            self.assertIn('max', Api._fields_with_new(settings))
            self.assertIn('max', Api._fields_with_new(settings))
            self.assertEqual(save.call_count, 1)

if __name__ == '__main__':
    unittest.main()
