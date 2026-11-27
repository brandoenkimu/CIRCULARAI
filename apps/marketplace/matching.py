"""Buyer match score for a listing = 0.40 material interest + 0.30 distance + 0.20 quantity fit + 0.10 reliability.
(The weights are the same ones shown on the landing page.)"""

import math

AREA_XY = {
    'Kerugoya': (-0.50, 37.28),
    'Kutus': (-0.56, 37.28),
    'Sagana': (-0.67, 37.21),
    'Wanguru': (-0.66, 37.35),
    'Mwea': (-0.72, 37.36),
    'Kagio': (-0.51, 37.30),
    'Baricho': (-0.56, 37.37),
    'Nairobi CBD': (-1.286, 36.82),
    'Westlands': (-1.267, 36.81),
    'Thika': (-1.033, 37.07),
    'Nyeri': (-0.42, 36.95),
}


def km(a, b):
    """Haversine distance between (lat, lon) pairs."""
    (la1, lo1), (la2, lo2) = a, b
    p = math.pi / 180
    d = (
        math.sin((la2 - la1) * p / 2) ** 2
        + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(d))


def point(obj):
    if getattr(obj, 'lat', None) is not None and getattr(obj, 'lon', None) is not None:
        return (obj.lat, obj.lon)
    return AREA_XY.get(obj.area, AREA_XY['Kerugoya'])


def score(listing, buyer, wanted_slugs=None):
    mat = 1.0 if (not wanted_slugs or listing.material.slug in wanted_slugs) else 0.2
    dist = max(0, 1 - km(point(listing), point(buyer)) / 150)
    qty = min(1, float(listing.kg) / 200)  # bulk buyers prefer volume; 200 kg+ is a full fit
    rel = listing.owner.reliability
    parts = {'material': mat, 'distance': dist, 'quantity': qty, 'reliability': rel}
    return round(100 * (0.4 * mat + 0.3 * dist + 0.2 * qty + 0.1 * rel)), parts
