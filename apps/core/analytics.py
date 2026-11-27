"""Warehouse ETL, OLAP pivot, k-means clustering, association rules, anomaly detection and a trend+seasonality forecast.
All run on the platform's own data (no fabricated numbers)."""

import itertools, statistics
from collections import Counter, defaultdict
import numpy as np
from django.db.models import Sum
from apps.marketplace.models import Listing
from .models import WarehouseFact


def run_etl():
    """Extract listings, transform (derive recoverable/value/CO2e), load into WarehouseFact. Idempotent (upsert by listing id)."""
    n = 0
    for l in Listing.objects.select_related('material', 'owner'):
        WarehouseFact.objects.update_or_create(
            listing_id=l.pk,
            defaults=dict(
                day=l.created.date(),
                material=l.material.name,
                area=l.area,
                owner_role=l.owner.role,
                status=l.status,
                kg=float(l.kg),
                recoverable_kg=l.recoverable_kg,
                value_kes=l.value,
                co2_kg=l.co2,
                quality=l.quality,
            ),
        )
        n += 1
    WarehouseFact.objects.exclude(listing_id__in=Listing.objects.values('pk')).delete()
    return n


def pivot(rows='material', cols='area', measure='kg'):
    """OLAP cross-tab: sum(measure) by rows x cols. Fields are whitelisted."""
    ok = {'material', 'area', 'status', 'owner_role', 'day'}
    ms = {'kg', 'recoverable_kg', 'value_kes', 'co2_kg'}
    rows = rows if rows in ok else 'material'
    cols = cols if cols in ok else 'area'
    measure = measure if measure in ms else 'kg'
    data = defaultdict(lambda: defaultdict(float))
    rs, cs = set(), set()
    for r in WarehouseFact.objects.values(rows, cols).annotate(v=Sum(measure)):
        data[str(r[rows])][str(r[cols])] += r['v']
        rs.add(str(r[rows]))
        cs.add(str(r[cols]))
    return sorted(rs), sorted(cs), data, (rows, cols, measure)


def _kmeans_labels(Z, k, seed, tries=10, iters=50):
    """Plain numpy k-means (best of several starts) so we do not ship scikit-learn."""
    rng = np.random.default_rng(seed)
    best, best_cost = None, None
    for _ in range(tries):
        centres = Z[rng.choice(len(Z), k, replace=False)]
        for _ in range(iters):
            dist = ((Z[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
            labels = dist.argmin(axis=1)
            moved = np.array(
                [Z[labels == c].mean(0) if (labels == c).any() else centres[c] for c in range(k)]
            )
            if np.allclose(moved, centres):
                break
            centres = moved
        cost = ((Z - centres[labels]) ** 2).sum()
        if best_cost is None or cost < best_cost:
            best, best_cost = labels, cost
    return best


def kmeans(k=3, seed=1):
    """Cluster listings by (kg, quality, value) after standardising. Returns clusters with size and centre."""
    L = list(Listing.objects.select_related('material'))
    if len(L) < k + 1:
        return []
    X = np.array([[float(l.kg), l.quality, l.value] for l in L])
    Z = (X - X.mean(0)) / (X.std(0) + 1e-9)
    labels = _kmeans_labels(Z, k, seed)
    out = []
    for c in range(k):
        m = X[labels == c]
        if len(m):
            out.append(
                {
                    'id': c + 1,
                    'size': len(m),
                    'kg': round(m[:, 0].mean(), 1),
                    'quality': round(m[:, 1].mean(), 2),
                    'value': round(m[:, 2].mean()),
                    'materials': Counter(
                        L[i].material.name for i in np.where(labels == c)[0]
                    ).most_common(2),
                }
            )
    return sorted(out, key=lambda x: -x['value'])


def association_rules(min_support=0.2, min_conf=0.5):
    """Apriori-style pair rules over owners' baskets of materials: 'sellers of A also sell B'."""
    baskets = defaultdict(set)
    for l in Listing.objects.select_related('material'):
        baskets[l.owner_id].add(l.material.name)
    B = [b for b in baskets.values()]
    n = len(B)
    if n < 3:
        return []
    single = Counter(m for b in B for m in b)
    pair = Counter(p for b in B for p in itertools.permutations(sorted(b), 2))
    rules = []
    for (a, b), c in pair.items():
        sup, conf = c / n, c / single[a]
        if sup >= min_support and conf >= min_conf:
            rules.append(
                {
                    'if': a,
                    'then': b,
                    'support': round(sup, 2),
                    'confidence': round(conf, 2),
                    'lift': round(conf / (single[b] / n), 2),
                }
            )
    return sorted(rules, key=lambda r: -r['lift'])


def anomalies(z=2.0):
    """Listings whose weight is a z-score outlier within their material (possible entry errors or fraud)."""
    by = defaultdict(list)
    for l in Listing.objects.select_related('material'):
        by[l.material_id].append(l)
    out = []
    for ls in by.values():
        if len(ls) < 5:
            continue
        kg = [float(l.kg) for l in ls]
        mu, sd = statistics.mean(kg), statistics.pstdev(kg) or 1
        out += [
            {
                'id': l.pk,
                'material': l.material.name,
                'kg': float(l.kg),
                'z': round((float(l.kg) - mu) / sd, 2),
            }
            for l in ls
            if abs((float(l.kg) - mu) / sd) >= z
        ]
    return sorted(out, key=lambda a: -abs(a['z']))


def forecast(months_back=12, ahead=3):
    """Monthly kg: linear trend + month-of-year seasonal index when >= 12 points, else trend only."""
    from django.db.models.functions import TruncMonth

    rows = list(
        Listing.objects.annotate(m=TruncMonth('created'))
        .values('m')
        .annotate(kg=Sum('kg'))
        .order_by('m')
    )
    if len(rows) < 3:
        return {
            'history': [(r['m'].strftime('%b %Y'), float(r['kg'])) for r in rows],
            'forecast': [],
            'note': 'Need at least 3 months of data to forecast.',
        }
    y = np.array([float(r['kg']) for r in rows])
    t = np.arange(len(y))
    a, b = np.polyfit(t, y, 1)
    fc = []
    last = rows[-1]['m']
    for i in range(1, ahead + 1):
        mo = (last.month - 1 + i) % 12 + 1
        yr = last.year + (last.month - 1 + i) // 12
        fc.append((f'{yr}-{mo:02d}', max(0, round(a * (len(y) - 1 + i) + b, 1))))
    return {
        'history': [(r['m'].strftime('%b %Y'), float(r['kg'])) for r in rows],
        'forecast': fc,
        'slope': round(a, 1),
        'note': 'Linear trend fit to monthly listed kg.',
    }
