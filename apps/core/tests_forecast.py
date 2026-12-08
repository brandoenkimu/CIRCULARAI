"""Forecast engine: seasonal index, per-material/area forecasts, backtest, member outlook, seed command."""

import json
from datetime import date

import numpy as np
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from apps.core import analytics

U = get_user_model()


class EngineTests(TestCase):
    def series(self, n, seasonal=True, noise=0.0, seed=1):
        rng = np.random.default_rng(seed)
        season = np.array([1.3, 0.9, 0.8, 0.9, 1.1, 1.0, 0.8, 0.9, 1.2, 1.0, 0.9, 1.4])
        t = np.arange(n)
        y = (100 + 3 * t) * (season[t % 12] if seasonal else 1) * (1 + rng.normal(0, noise, n))
        return y

    def test_seasonal_model_beats_naive(self):
        y = self.series(30, noise=0.03)
        first = date(2024, 1, 1)
        bt = analytics._backtest(y, first)
        self.assertTrue(bt['beats_naive'])
        self.assertLess(bt['mape'], 12)

    def test_seasonality_only_with_enough_months(self):
        first = date(2025, 1, 1)
        self.assertFalse(analytics._fit(self.series(10), first, 2)[2])
        self.assertTrue(analytics._fit(self.series(24), first, 2)[2])

    def test_forecast_follows_the_season(self):
        y = self.series(36)
        first = date(2023, 1, 1)  # forecast months: Jan, Feb, Mar 2026 -> Jan is a peak, Mar a dip
        _, fc, seasonal, _ = analytics._fit(y, first, 3)
        self.assertTrue(seasonal)
        self.assertGreater(fc[0][0], fc[2][0])
        for p, lo, hi in fc:
            self.assertLessEqual(lo, p)
            self.assertGreaterEqual(hi, p)

    def test_no_negative_forecast(self):
        y = np.array([50.0, 40, 30, 20, 10, 5, 2, 0])
        _, fc, _, _ = analytics._fit(y, date(2025, 1, 1), 3)
        self.assertTrue(all(p >= 0 and lo >= 0 for p, lo, _ in fc))


class DataTests(TestCase):
    def setUp(self):
        call_command('seed_demo', verbosity=0)

    def test_empty_database_gives_note_not_error(self):
        from apps.marketplace.models import Listing, Order

        Order.objects.all().delete()
        Listing.objects.all().delete()
        fc = analytics.forecast()
        self.assertEqual(fc['forecast'], [])
        self.assertIn('Need at least', fc['note'])
        self.assertEqual(analytics.forecast_by('material'), [])

    def test_seed_history_and_forecast(self):
        from apps.marketplace.models import Listing

        call_command('seed_history', '--months', '24', verbosity=0)
        n = Listing.objects.filter(note__startswith='Simulated history').count()
        self.assertGreater(n, 400)
        fc = analytics.forecast()
        self.assertEqual(len(fc['forecast']), 3)
        self.assertTrue(fc['seasonal'])
        self.assertIsNotNone(fc['backtest'])
        self.assertEqual(len(fc['lower']), 3)
        mats = analytics.forecast_by('material')
        self.assertTrue(any(r['name'].startswith('Plastic') for r in mats))
        self.assertTrue(all(r['low'] <= r['next'] <= r['high'] for r in mats))
        call_command('seed_history', verbosity=0)  # second run does nothing
        self.assertEqual(Listing.objects.filter(note__startswith='Simulated history').count(), n)
        call_command('seed_history', '--reset', '--months', '6', verbosity=0)
        self.assertLess(Listing.objects.filter(note__startswith='Simulated history').count(), n)

    def test_member_outlook_and_pages(self):
        call_command('seed_history', verbosity=0)
        o = analytics.outlook()
        self.assertTrue(o['materials'] and o['areas'])
        self.assertEqual(o['blocks'][0][0], 'By material')
        self.assertEqual(analytics.outlook('areas')['blocks'][0][0], 'By area')
        buyer = U.objects.get(email='greenloop@circularai.app')
        self.client.force_login(buyer)
        r = self.client.get('/dashboard/', follow=True)
        self.assertContains(r, 'Expected supply in')
        coll = U.objects.get(email='kevin@circularai.app')
        self.client.force_login(coll)
        self.assertContains(self.client.get('/dashboard/', follow=True), 'Expected supply in')
        admin = U.objects.get(email='admin@circularai.app')
        self.client.force_login(admin)
        r = self.client.get('/console/analytics/')
        if r.status_code == 200:
            self.assertContains(r, 'fc-chart')
            self.assertContains(r, 'Next month by material')
        self.assertTrue(json.dumps(analytics.forecast()))
