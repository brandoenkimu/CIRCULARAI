"""Weekly totals for the dashboard bar charts."""

from datetime import timedelta
from django.utils import timezone


def weekly(rows, weeks=8):
    """rows = iterable of (datetime, number). Returns (series, total) where series = [(label, value, percent_of_max)] oldest first."""
    today = timezone.now().date()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    buckets = [0.0] * weeks
    for d, v in rows:
        i = ((d.date() if hasattr(d, 'date') else d) - start).days // 7
        if 0 <= i < weeks:
            buckets[i] += float(v or 0)
    mx = max(buckets) or 1
    return [
        (
            (start + timedelta(weeks=i)).strftime('%d %b'),
            round(v) if v >= 10 else round(v, 1),
            round(v / mx * 100),
        )
        for i, v in enumerate(buckets)
    ], round(sum(buckets))
