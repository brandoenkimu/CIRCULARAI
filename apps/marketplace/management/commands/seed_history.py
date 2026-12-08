"""python manage.py seed_history [--months 24] [--reset]

Adds SIMULATED listing history (default 24 months) so the forecasting page has enough data to show
trend and seasonality in a demo. Every row is marked "Simulated history" in its note so it can be told
apart from real activity, and --reset removes exactly those rows. Run seed_demo first (materials + users).
"""

import random
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.marketplace.matching import AREA_XY
from apps.marketplace.models import Listing, Material

TAG = 'Simulated history'
# Month-of-year factors (Jan..Dec), 1.0 = average. Rough local rhythm: school terms (Jan, May, Sep),
# festive season (Dec), harvest and market weeks.
SEASON = {
    'plastic': [1.05, 0.9, 0.95, 1.1, 1.0, 0.9, 0.9, 0.95, 1.0, 1.0, 1.1, 1.35],
    'glass': [0.9, 0.85, 0.9, 1.0, 0.95, 0.9, 0.9, 0.95, 1.0, 1.05, 1.15, 1.5],
    'metal': [1.0, 1.0, 1.05, 1.0, 1.0, 0.95, 0.95, 1.0, 1.05, 1.05, 1.0, 0.95],
    'paper': [1.35, 1.0, 0.9, 0.85, 1.25, 0.95, 0.85, 0.9, 1.3, 0.95, 0.85, 0.8],
    'cardboard': [1.2, 0.95, 0.95, 1.0, 1.1, 0.95, 0.9, 0.95, 1.1, 1.0, 1.05, 1.25],
    'general': [1.0, 0.95, 1.0, 1.0, 1.0, 0.95, 0.95, 1.0, 1.0, 1.0, 1.05, 1.2],
}
BASE = {'plastic': 9, 'glass': 4, 'metal': 3, 'paper': 6, 'cardboard': 6, 'general': 3}  # listings / month
AREA_W = {'Kerugoya': 3, 'Kutus': 2, 'Sagana': 2, 'Wanguru': 1, 'Mwea': 2}


def month_start(d, k):
    m = d.month - 1 + k
    return d.replace(year=d.year + m // 12, month=m % 12 + 1, day=1)


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument('--months', type=int, default=24)
        p.add_argument('--seed', type=int, default=11)
        p.add_argument('--reset', action='store_true', help='delete earlier simulated rows first')

    def handle(self, *a, **o):
        U = get_user_model()
        owners = list(U.objects.filter(role='generator', is_active=True))
        mats = {m.slug: m for m in Material.objects.all()}
        if not owners or not mats:
            raise CommandError('Run "python manage.py seed_demo" first (it creates materials and users).')
        sim = Listing.objects.filter(note__startswith=TAG)
        if o['reset']:
            n = sim.count()
            sim.delete()
            self.stdout.write(f'removed {n} simulated rows')
        elif sim.exists():
            self.stdout.write('Simulated history already present. Use --reset to rebuild it.')
            return
        rnd = random.Random(o['seed'])
        now = timezone.now()
        first = month_start(now.date().replace(day=1), -o['months'])
        rows = []
        for i in range(o['months'] + 1):  # includes the running month so far
            ms = month_start(first, i)
            running = ms.year == now.year and ms.month == now.month
            trend = 1 + 0.025 * i  # the platform grows about 2.5 % a month
            for slug, base in BASE.items():
                m = mats.get(slug)
                if not m:
                    continue
                lam = base * trend * SEASON[slug][ms.month - 1] * rnd.uniform(0.85, 1.15)
                count = max(0, round(lam * (now.day / 30 if running else 1)))
                for _ in range(count):
                    area = rnd.choices(list(AREA_W), weights=list(AREA_W.values()))[0]
                    la, lo = AREA_XY.get(area, (-0.5, 37.3))
                    day = rnd.randint(1, min(28, now.day if running else 28))
                    when = timezone.make_aware(
                        datetime(ms.year, ms.month, day, rnd.randint(6, 19), rnd.randint(0, 59))
                    )
                    rows.append(
                        (
                            Listing(
                                owner=rnd.choice(owners),
                                material=m,
                                kg=Decimal(rnd.choice([15, 25, 40, 60, 80, 120, 200, 300])),
                                quality=round(rnd.uniform(0.55, 0.95), 2),
                                area=area,
                                lat=la + rnd.uniform(-0.01, 0.01),
                                lon=lo + rnd.uniform(-0.01, 0.01),
                                note=f'{TAG} (demo data)',
                                status='open' if (now - when) < timedelta(days=30) else 'sold',
                            ),
                            when,
                        )
                    )
        objs = Listing.objects.bulk_create([r[0] for r in rows])
        for obj, (_, when) in zip(objs, rows):
            obj.created = when  # created is auto_now_add, so set the real date after saving
        Listing.objects.bulk_update(objs, ['created'], batch_size=500)
        self.stdout.write(
            f'added {len(objs)} simulated listings over {o["months"]} months. Remove with: seed_history --reset'
        )
