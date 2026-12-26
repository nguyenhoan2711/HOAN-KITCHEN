"""Unit tests for the read-only FoodAPI probe, no Django/MySQL dependencies."""
import json
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

from winmart_sync.foodapi_probe import FoodAPIProbeError, get_latest_food_prices

class DummyResponse:
    status = 200
    def __init__(self, body): self.body = body
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, n): return self.body[:n]

class ProbeTests(unittest.TestCase):
    def test_valid_response_and_bearer_header_and_no_secret_in_url(self):
        content = {'data': [{'item': {'name': 'Rice', 'unit': 'kg'},
                             'place': {'country': 'VN'}, 'month': '2026-10',
                             'kind': 'observed', 'price': {'local': 35000, 'currency': 'VND'}, 'places': 5}],
                   'published': '2026-10', 'count': 1}
        opened = []
        def opener(req, timeout=0):
            opened.append(req)
            return DummyResponse(json.dumps(content).encode())
        result = get_latest_food_prices(key='SENSITIVE_TEST_KEY', opener=opener)
        self.assertEqual(result['rows'][0]['price'], 35000)
        self.assertNotIn('SENSITIVE_TEST_KEY', opened[0].full_url)
        self.assertEqual(opened[0].get_header('Authorization'), 'Bearer SENSITIVE_TEST_KEY')
        self.assertIn('country=VN', opened[0].full_url)
        self.assertIn('kind=observed', opened[0].full_url)

    def test_no_key(self):
        with self.assertRaisesRegex(FoodAPIProbeError, 'Thiếu FOODAPI_API_KEY'):
            get_latest_food_prices(key='')

    def test_http_401(self):
        def opener(*args, **kwargs): raise HTTPError('https://api.foodapi.net', 401, 'bad key', {}, None)
        with self.assertRaisesRegex(FoodAPIProbeError, '401'):
            get_latest_food_prices(key='TEST_KEY', opener=opener)

    def test_http_403(self):
        def opener(*args, **kwargs): raise HTTPError('https://api.foodapi.net', 403, 'forbidden', {}, None)
        with self.assertRaisesRegex(FoodAPIProbeError, '403'):
            get_latest_food_prices(key='TEST_KEY', opener=opener)

    def test_http_429(self):
        def opener(*args, **kwargs): raise HTTPError('https://api.foodapi.net', 429, 'limit', {}, None)
        with self.assertRaisesRegex(FoodAPIProbeError, '429'):
            get_latest_food_prices(key='TEST_KEY', opener=opener)

    def test_offline(self):
        def opener(*args, **kwargs): raise URLError('DNS failure')
        with self.assertRaisesRegex(FoodAPIProbeError, 'Không kết nối'):
            get_latest_food_prices(key='TEST_KEY', opener=opener)

    def test_malformed_json(self):
        with self.assertRaisesRegex(FoodAPIProbeError, 'JSON'):
            get_latest_food_prices(key='TEST_KEY', opener=lambda *a, **k: DummyResponse(b'NOT JSON'))

    def test_invalid_country(self):
        with self.assertRaisesRegex(FoodAPIProbeError, 'country'):
            get_latest_food_prices(key='TEST_KEY', country='Viet Nam')

    def test_discard_foreign_currency_rows(self):
        content={'data':[{'item':{'name':'Rice','unit':'kg'},'place':{'country':'TH'}, 'price':{'local':12,'currency':'THB'}}]}
        res=get_latest_food_prices(key='TEST_KEY',opener=lambda *a,**k:DummyResponse(json.dumps(content).encode()))
        self.assertFalse(res['rows'])

if __name__ == '__main__': unittest.main()
