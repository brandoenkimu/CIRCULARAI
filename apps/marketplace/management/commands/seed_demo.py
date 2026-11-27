"""python manage.py seed_demo  -> materials, demo users (password demo1234), listings, orders, pickups."""

import random
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from apps.marketplace.models import Material, Listing, Order
from apps.logistics.models import Pickup
from apps.chat.models import Conversation, Message

MATS = [
    ('plastic', 'Plastic (PET/HDPE)', 28, 0.72, 1.5, 'plastic'),
    ('glass', 'Glass', 6, 0.9, 0.3, 'glass'),
    ('metal', 'Metal / aluminium', 90, 0.85, 8.0, 'metal'),
    ('paper', 'Paper', 12, 0.7, 0.9, 'paper'),
    ('cardboard', 'Cardboard', 10, 0.75, 0.8, 'cardboard'),
    ('general', 'Mixed / general waste', 2, 0.2, 0.1, 'trash'),
]


class Command(BaseCommand):
    def handle(self, *a, **o):
        U = get_user_model()
        random.seed(3)
        for s, n, p, r, c, l in MATS:
            Material.objects.update_or_create(
                slug=s,
                defaults=dict(name=n, price_per_kg=p, recovery_rate=r, co2_per_kg=c, scan_label=l),
            )
        spec = [
            ('amina@circularai.app', 'Amina Wanjiru', 'generator', 'Kerugoya', '254700000001'),
            ('kevin@circularai.app', 'Kevin Mwangi', 'collector', 'Kutus', '254700000002'),
            (
                'greenloop@circularai.app',
                'GreenLoop Recyclers',
                'buyer',
                'Nairobi CBD',
                '254700000003',
            ),
            ('help@circularai.app', 'Support Desk', 'support', 'Kerugoya', '254700000004'),
            ('admin@circularai.app', 'Platform Admin', 'admin', 'Kerugoya', '254700000005'),
            ('brian@circularai.app', 'Brian Otieno', 'generator', 'Sagana', '254700000006'),
            ('peter@circularai.app', 'Peter Njeru', 'collector', 'Sagana', '254700000007'),
            ('grace@circularai.app', 'Grace Muthoni', 'collector', 'Mwea', '254700000008'),
            ('ecoplast@circularai.app', 'EcoPlast Works', 'manufacturer', 'Kutus', '254700000009'),
            (
                'papermill@circularai.app',
                'Mwea Paper Mills',
                'manufacturer',
                'Mwea',
                '254700000010',
            ),
        ]
        us = {}
        for e, n, r, ar, ph in spec:
            u, _ = U.objects.get_or_create(
                email=e,
                defaults=dict(
                    name=n,
                    role=r,
                    area=ar,
                    phone=ph,
                    is_demo=True,
                    email_verified=True,
                    is_staff=(r == 'admin'),
                    is_superuser=(r == 'admin'),
                ),
            )
            u.set_password('demo1234')
            u.save()
            us[r if r != 'generator' or e.startswith('amina') else 'gen2'] = (
                u if r != 'collector' or e.startswith('kevin') else us.get('collector')
            )
        if not Listing.objects.exists():
            mats = list(Material.objects.all())
            owners = [us['generator'], us['gen2']]
            for i in range(10):
                m = random.choice(mats)
                Listing.objects.create(
                    owner=random.choice(owners),
                    material=m,
                    kg=Decimal(random.choice([15, 40, 80, 120, 250, 400])),
                    quality=round(random.uniform(0.55, 0.95), 2),
                    area=random.choice(['Kerugoya', 'Kutus', 'Sagana', 'Wanguru', 'Mwea']),
                    note='Sorted and dry',
                )
        from apps.logistics.models import CollectorProfile
        from apps.marketplace.matching import AREA_XY

        for u in U.objects.filter(role='collector'):
            la, lo = AREA_XY[u.area]
            CollectorProfile.objects.get_or_create(
                user=u,
                defaults=dict(
                    lat=la,
                    lon=lo,
                    capacity_kg=700 if u.email.startswith('kevin') else 900,
                    radius_km=25,
                ),
            )
        from apps.firms.models import Firm, Product

        for e, nm, ar, rad, mats, prods in [
            (
                'ecoplast@circularai.app',
                'EcoPlast Works',
                'Kutus',
                35,
                ['plastic'],
                [
                    ('Recycled plastic bucket 20L', 450, 40, 'plastic'),
                    ('Fencing post (recycled plastic)', 900, 25, 'plastic'),
                ],
            ),
            (
                'papermill@circularai.app',
                'Mwea Paper Mills',
                'Mwea',
                30,
                ['paper', 'cardboard'],
                [
                    ('Recycled exercise books (pack of 10)', 600, 80, 'paper'),
                    ('Egg trays (tray of 30)', 120, 200, 'cardboard'),
                ],
            ),
        ]:
            ow = U.objects.get(email=e)
            la, lo = AREA_XY[ar]
            f, _ = Firm.objects.get_or_create(
                owner=ow,
                defaults=dict(
                    name=nm,
                    area=ar,
                    lat=la,
                    lon=lo,
                    radius_km=rad,
                    phone=ow.phone,
                    about='Turns recovered material into everyday reusable products.',
                    verified=True,
                ),
            )
            f.materials.set(Material.objects.filter(slug__in=mats))
            for pn, pr, st, ms in prods:
                Product.objects.get_or_create(
                    firm=f,
                    name=pn,
                    defaults=dict(
                        price=pr,
                        stock=st,
                        made_from=Material.objects.get(slug=ms),
                        about='Made from locally recovered material.',
                    ),
                )
        l = Listing.objects.filter(owner=us['generator']).first()
        if l and not Order.objects.exists():
            o = Order.objects.create(
                listing=l, buyer=us['buyer'], amount=max(10, l.value) + 600, delivery_fee=600
            )
            Pickup.objects.create(
                listing=l, generator=l.owner, collector=us['collector'], status='scheduled'
            )
        self.stdout.write('Seeded. Demo password: demo1234')
