from unittest import TestCase
from unittest.mock import patch
from app import reviews

SOURCE = {'name': reviews.MAP_YANDEX, 'url': 'https://yandex.ru/maps/org/123456789/reviews/'}
def rows(count, start=0):
    return [{'text': 'Отзыв посетителя номер %d' % i, 'rating': 5} for i in range(start, start+count)]

class ReviewFallbackTests(TestCase):
    def test_collect_never_requests_2gis(self):
        with patch('app.reviews._load', return_value=({**SOURCE,'count':30}, rows(30))) as load:
            result = reviews.collect({'url':'https://2gis.ru/moscow/firm/70000001022723330','yandex':SOURCE['url']})
        load.assert_called_once_with(SOURCE, '')
        self.assertEqual(len(result['items']),30)
        self.assertTrue(all(row['sources']==[reviews.MAP_YANDEX] for row in result['items']))

    def test_2gis_only_lead_has_no_review_sources(self):
        with patch('app.reviews._download') as download:
            result = reviews.collect({'url':'https://2gis.ru/moscow/firm/70000001022723330'})
        download.assert_not_called()
        self.assertEqual(result['sources'],[])

    def test_http_failure_uses_browser(self):
        with patch('app.reviews._download',side_effect=reviews.Unavailable('redirect')), patch('app.reviews._browser_reviews',return_value=rows(30)) as browser:
            info, result=reviews._load(SOURCE,'chrome.exe')
        browser.assert_called_once_with(SOURCE,'chrome.exe')
        self.assertEqual(len(result),30)
        self.assertNotIn('error',info)

    def test_http_twenty_extended_to_thirty_with_deduplication(self):
        with patch('app.reviews._download',return_value=rows(20)),patch('app.reviews._browser_reviews',return_value=rows(30)):
            info,result=reviews._load(SOURCE,'chrome.exe')
        self.assertEqual(len(result),30)
        self.assertEqual(info['count'],30)

    def test_browser_failure_keeps_available_http_reviews(self):
        with patch('app.reviews._download',return_value=rows(20)),patch('app.reviews._browser_reviews',side_effect=reviews.Unavailable('captcha')):
            info,result=reviews._load(SOURCE,'chrome.exe')
        self.assertEqual(len(result),20)
        self.assertEqual(info['count'],20)

    def test_thirty_http_reviews_do_not_need_browser(self):
        with patch('app.reviews._download',return_value=rows(30)),patch('app.reviews._browser_reviews') as browser:
            info,result=reviews._load(SOURCE,'chrome.exe')
        browser.assert_not_called()
        self.assertEqual(len(result),30)

    def test_old_2gis_cache_is_not_current(self):
        self.assertFalse(reviews.current_sample({'items':[{'sources':['2ГИС']}]}))
        self.assertFalse(reviews.current_sample({'policy':reviews.SAMPLE_POLICY,'items':[{'sources':['2ГИС']}]}))
        self.assertTrue(reviews.current_sample({'policy':reviews.SAMPLE_POLICY,'items':[{'sources':['Яндекс Карты']}]}))

    def test_browser_scroll_collects_thirty_distinct_reviews(self):
        from unittest.mock import MagicMock
        tab = MagicMock()
        tab.Page.navigate.return_value = {}
        def page(start, count):
            html = ''.join('<div class="business-review-view__body-text">Отзыв посетителя номер %d</div>' % i for i in range(start,start+count))
            return {'result':{'value':{'url':SOURCE['url'],'html':html}}}
        tab.Runtime.evaluate.side_effect = [page(0,20), {}, page(20,10)]
        chrome = MagicMock(remote_port=12345)
        with patch('parser_2gis.chrome.browser.ChromeBrowser',return_value=chrome),patch('pychrome.Tab',return_value=tab),patch('app.reviews.requests.Session') as session,patch('app.reviews.time.sleep'),patch('app.reviews.time.monotonic',side_effect=[0,0,1,2]):
            session.return_value.__enter__.return_value.put.return_value.__enter__.return_value.json.return_value = {'id':'test'}
            result = reviews._browser_reviews(SOURCE,'chrome.exe')
        self.assertEqual(len(result),30)
        chrome.close.assert_called_once()
        tab.stop.assert_called_once()
