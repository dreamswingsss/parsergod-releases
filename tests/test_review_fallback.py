from unittest import TestCase
from unittest.mock import patch, MagicMock
from app import reviews

SOURCE = {'name': reviews.MAP_2GIS, 'url': 'https://2gis.ru/moscow/firm/70000001022723330/tab/reviews'}
HTML = '<div class="_1k5soqfl"><div class="_49x36f">Очень хороший сервис и внимательные сотрудники.</div></div>'
ROWS = reviews.extract_html(HTML)

class ReviewFallbackTests(TestCase):
    def test_redirect_failure_uses_browser(self):
        with patch('app.reviews._download', side_effect=reviews.Unavailable('Карта перенаправила на другую страницу.')), patch('app.reviews._browser_reviews', return_value=ROWS) as browser:
            info, rows = reviews._load(SOURCE, 'chrome.exe')
        browser.assert_called_once_with(SOURCE, 'chrome.exe')
        self.assertEqual(rows, ROWS)
        self.assertNotIn('error', info)

    def test_browser_error_is_reported_without_false_zero(self):
        with patch('app.reviews._download', side_effect=reviews.Unavailable('redirect')), patch('app.reviews._browser_reviews', side_effect=reviews.Unavailable('Нужна проверка на сайте.')):
            info, rows = reviews._load(SOURCE, 'chrome.exe')
        self.assertIn('проверка', info['error'])
        self.assertIsNone(info['count'])
        self.assertEqual(rows, [])

    def test_redirect_without_browser_preserves_original_error(self):
        with patch('app.reviews._download', side_effect=reviews.Unavailable('redirect')):
            info, _ = reviews._load(SOURCE, '')
        self.assertEqual(info['error'], 'redirect')

    def test_explicit_browser_load_skips_failed_http_path(self):
        with patch('app.reviews._download') as download, patch('app.reviews._browser_reviews', return_value=ROWS) as browser:
            info, rows = reviews._load(SOURCE, 'chrome.exe', True)
        download.assert_not_called()
        browser.assert_called_once_with(SOURCE, 'chrome.exe', visible=True)
        self.assertEqual(info['count'], 1)

    def test_redirect_keeps_firm_id_and_rejects_other_firms(self):
        self.assertTrue(reviews._same_card('https://m.2gis.ru/moscow/firm/70000001022723330?x=1', SOURCE['url'], reviews.MAP_2GIS))
        self.assertFalse(reviews._same_card('https://2gis.ru/moscow/firm/70000001022723331', SOURCE['url'], reviews.MAP_2GIS))
        self.assertFalse(reviews._same_card('https://2gis.ru.example/firm/70000001022723330', SOURCE['url'], reviews.MAP_2GIS))

    def browser_result(self, pages, visible=False):
        tab = MagicMock()
        tab.Page.navigate.return_value = {}
        tab.Runtime.evaluate.side_effect = [{'result': {'value': page}} for page in pages]
        chrome = MagicMock(remote_port=12345)
        with patch('parser_2gis.chrome.browser.ChromeBrowser', return_value=chrome) as factory, patch('pychrome.Tab', return_value=tab), patch('app.reviews.requests.Session') as session, patch('app.reviews.time.sleep'), patch('app.reviews.time.monotonic', side_effect=[0,0,1,2,31]):
            session.return_value.__enter__.return_value.put.return_value.__enter__.return_value.json.return_value = {'id': 'test'}
            rows = reviews._browser_reviews(SOURCE, 'chrome.exe', visible=visible)
        chrome.close.assert_called_once()
        tab.stop.assert_called_once()
        self.assertEqual(factory.call_args.args[0].headless, not visible)
        return rows

    def test_delayed_reviews_replace_same_length_placeholder(self):
        rows = self.browser_result([{'url':SOURCE['url'], 'html':' ' * len(HTML)}, {'url':SOURCE['url'], 'html':HTML}])
        self.assertEqual(rows, ROWS)

    def test_visible_browser_waits_for_completed_challenge(self):
        rows = self.browser_result([{'url':'https://2gis.ru/captcha', 'html':'<title>captcha</title>'}, {'url':SOURCE['url'], 'html':HTML}], visible=True)
        self.assertEqual(rows, ROWS)
