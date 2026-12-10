"""Warehouse ETL, OLAP pivot, k-means clustering, association rules, anomaly detection and a trend+seasonality forecast with backtest.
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


# ----------------------------------------------------------------------------- forecasting
MIN_POINTS = 3  # months of history before any forecast is shown
SEASON_MIN = 18  # months needed before a seasonal index is trusted (1.5 yearly cycles)
Z80 = 1.2816  # 80 % prediction interval


def _month_add(d, k):
    m = d.month - 1 + k
    return d.replace(year=d.year + m // 12, month=m % 12 + 1, day=1)


def _fit(y, first_month, ahead, seasonal=True):
    """Trend x seasonal-index model on a gap-free monthly series.
    1. least-squares line through the series (trend);
    2. ratio-to-trend per calendar month, averaged and shrunk towards 1 (seasonal index);
    3. forecast = trend x index, with an 80 % band from the residual spread.
    Returns (fitted, [(pred, low, high)...], used_seasonality)."""
    n = len(y)
    t = np.arange(n, dtype=float)
    b, a = np.polyfit(t, y, 1) if n >= 2 else (0.0, float(y[0]))
    trend = a + b * t
    use_season = seasonal and n >= SEASON_MIN
    idx = np.ones(12)
    if use_season:
        ratio = defaultdict(list)
        for i in range(n):
            if trend[i] > 1e-9:
                ratio[_month_add(first_month, i).month - 1].append(y[i] / trend[i])
        for mo, r in ratio.items():
            k = len(r)
            idx[mo] = 1 + (np.mean(r) - 1) * (k / (k + 1))  # shrink: few years of data -> be modest
        idx = idx / idx.mean()
    fitted = trend * np.array([idx[_month_add(first_month, i).month - 1] for i in range(n)])
    dof = max(n - (3 if use_season else 2), 1)
    sigma = float(np.sqrt(np.sum((y - fitted) ** 2) / dof))
    tbar, sxx = t.mean(), max(float(np.sum((t - t.mean()) ** 2)), 1e-9)
    out = []
    for h in range(1, ahead + 1):
        ti = n - 1 + h
        mo = _month_add(first_month, ti).month - 1
        pred = max(0.0, (a + b * ti) * idx[mo])
        half = Z80 * sigma * np.sqrt(1 + 1 / n + (ti - tbar) ** 2 / sxx)
        out.append((pred, max(0.0, pred - half), pred + half))
    return fitted, out, use_season, float(b)


def _backtest(y, first_month):
    """Hold out the last months, forecast them from the rest, report the error (and a naive baseline)."""
    n = len(y)
    h = min(3, max(n // 4, 0))
    if n - h < MIN_POINTS or h < 1:
        return None
    _, pr, _, _ = _fit(y[: n - h], first_month, h)
    pred = np.array([p[0] for p in pr])
    act = y[n - h :]
    naive = np.full(h, y[n - h - 1])  # "next month will look like this month"
    nz = act > 0
    mape = float(np.mean(np.abs(pred[nz] - act[nz]) / act[nz]) * 100) if nz.any() else None
    nmape = float(np.mean(np.abs(naive[nz] - act[nz]) / act[nz]) * 100) if nz.any() else None
    wape = float(np.abs(pred - act).sum() / max(act.sum(), 1e-9) * 100)
    return {
        'months': h,
        'mape': None if mape is None else round(mape, 1),
        'wape': round(wape, 1),
        'naive_mape': None if nmape is None else round(nmape, 1),
        'beats_naive': bool(mape is not None and nmape is not None and mape <= nmape),
    }


def _last_full_month():
    """The most recent month that is complete (the running month only counts in its last days)."""
    from django.utils import timezone

    today = timezone.localdate()
    this_month = today.replace(day=1)
    return this_month if today.day >= 28 else _month_add(this_month, -1)


def _monthly(rows_by_month):
    """{first-of-month date: kg} -> (gap-free numpy series, first month, partial-month-ignored flag).
    Months with no listings count as 0 kg, and the running month is left out until it is nearly over."""
    from django.utils import timezone

    if not rows_by_month:
        return np.array([]), None, False
    end = _last_full_month()
    partial = timezone.localdate().replace(day=1) in rows_by_month and end < timezone.localdate().replace(day=1)
    months = sorted(m for m in rows_by_month if m <= end)
    if not months:
        return np.array([]), None, partial
    first = months[0]
    n = (end.year - first.year) * 12 + end.month - first.month + 1
    y = np.array([float(rows_by_month.get(_month_add(first, i), 0.0)) for i in range(n)])
    return y, first, partial


def _confidence(bt, n):
    if n < 6 or bt is None or bt['mape'] is None:
        return 'thin'
    return 'good' if bt['mape'] <= 20 else ('fair' if bt['mape'] <= 35 else 'rough')


def _model(rows_by_month, ahead):
    y, first, partial = _monthly(rows_by_month)
    n = len(y)
    if n < MIN_POINTS:
        return None, y, first, partial
    fitted, fc, seasonal, slope = _fit(y, first, ahead)
    bt = _backtest(y, first)
    return (
        {
            'forecast': fc,
            'seasonal': seasonal,
            'slope': slope,
            'backtest': bt,
            'confidence': _confidence(bt, n),
        },
        y,
        first,
        partial,
    )


def _listing_rows(by=None):
    from django.db.models.functions import TruncMonth

    q = Listing.objects.annotate(m=TruncMonth('created'))
    keys = ['m'] + ([by] if by else [])
    return q.values(*keys).annotate(kg=Sum('kg')).order_by('m')


def forecast(months_back=36, ahead=3):
    """Total listed kg per month, forecast `ahead` months with trend + seasonal index and an 80 % band.
    The result also carries a backtest (error on held-out months) so the forecast can be judged."""
    by_month = {}
    for r in _listing_rows():
        by_month[r['m'].date().replace(day=1) if hasattr(r['m'], 'date') else r['m']] = float(r['kg'])
    model, y, first, partial = _model(by_month, ahead)
    hist = [(_month_add(first, i).strftime('%b %Y'), round(float(v), 1)) for i, v in enumerate(y)] if first else []
    hist = hist[-months_back:]
    if model is None:
        return {
            'history': hist,
            'forecast': [],
            'lower': [],
            'upper': [],
            'note': 'Need at least 3 full months of data to forecast.',
            'backtest': None,
            'seasonal': False,
            'confidence': 'thin',
            'partial_month_ignored': partial,
        }
    last = _month_add(first, len(y) - 1)
    labels = [_month_add(last, h).strftime('%b %Y') for h in range(1, ahead + 1)]
    fc = model['forecast']
    bt = model['backtest']
    how = 'trend x seasonal index' if model['seasonal'] else 'linear trend (seasonality needs 18+ months)'
    note = f'Method: {how}; band = 80 % range.'
    if bt and bt['mape'] is not None:
        note += f" Backtest on the last {bt['months']} months: error {bt['mape']} % (naive guess {bt['naive_mape']} %)."
    return {
        'history': hist,
        'forecast': [(labels[i], round(fc[i][0], 1)) for i in range(ahead)],
        'lower': [round(fc[i][1], 1) for i in range(ahead)],
        'upper': [round(fc[i][2], 1) for i in range(ahead)],
        'slope': round(model['slope'], 1),
        'seasonal': model['seasonal'],
        'backtest': bt,
        'confidence': model['confidence'],
        'partial_month_ignored': partial,
        'note': note,
    }


def forecast_by(dim='material', ahead=1):
    """Next-month expected kg for every material (dim='material') or area (dim='area'), biggest first."""
    key = 'material__name' if dim == 'material' else 'area'
    groups = defaultdict(dict)
    for r in _listing_rows(key):
        d = r['m'].date().replace(day=1) if hasattr(r['m'], 'date') else r['m']
        groups[r[key]][d] = float(r['kg'])
    out = []
    for name, by_month in groups.items():
        model, y, first, partial = _model(by_month, ahead)
        if model is None:
            continue
        pred, lo, hi = model['forecast'][0]
        last_kg = float(np.mean(y[-3:]))  # compare with the recent average: one quiet month should not look like a surge
        out.append(
            {
                'name': name,
                'next': round(pred, 1),
                'low': round(lo, 1),
                'high': round(hi, 1),
                'last': round(last_kg, 1),
                'change_pct': round((pred - last_kg) / last_kg * 100) if last_kg > 0 else None,
                'confidence': model['confidence'],
                'mape': (model['backtest'] or {}).get('mape'),
                'seasonal': model['seasonal'],
            }
        )
    out.sort(key=lambda r: -r['next'])
    return out


def outlook(first='materials', ahead=1):
    """What members see: expected supply next month by material and by area (no personal data).
    `first` puts the list most useful to the reader on top (buyers: materials, collectors: areas)."""
    nxt = _month_add(_last_full_month(), 1)
    mats = forecast_by('material', ahead)[:6]
    areas = forecast_by('area', ahead)[:6]
    blocks = [('By material', mats), ('By area', areas)]
    if first == 'areas':
        blocks.reverse()
    return {
        'month': nxt.strftime('%B %Y'),
        'materials': mats,
        'areas': areas,
        'blocks': blocks,
        'note': 'Expected kg listed on CircularAI, from past listings (trend + seasonality). Arrows compare with the average of the last 3 months. A guide, not a promise.',
    }
