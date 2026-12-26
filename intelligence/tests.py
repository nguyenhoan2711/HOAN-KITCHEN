from django.test import TestCase
from django.urls import reverse

class TrendFilterTests(TestCase):
    def test_full_page_contains_filter_and_results(self):
        response = self.client.get(reverse('trends'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="trendPeriodForm"')
        self.assertContains(response, 'id="trendResults"')

    def test_async_request_only_returns_results(self):
        response = self.client.get(reverse('trends'), {'period': 'month'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '<html')
        self.assertContains(response, 'Được xem')

    def test_unknown_period_defaults_week(self):
        response=self.client.get(reverse('trends'),{'period':'unknown'})
        self.assertEqual(response.context['period'],'week')
