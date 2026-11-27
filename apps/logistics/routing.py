"""Collection route optimisation: nearest-neighbour tour from the collector's base, improved with 2-opt."""

from apps.marketplace.matching import km, point


def tour_length(base, pts):
    seq = [base] + pts + [base]
    return sum(km(seq[i], seq[i + 1]) for i in range(len(seq) - 1))


def optimise(base, stops):
    """stops: list of (id, (lat, lon)). Returns (ordered ids, km_before, km_after)."""
    if not stops:
        return [], 0, 0
    naive = [p for _, p in stops]
    before = tour_length(base, naive)
    left = list(stops)
    cur = base
    order = []
    while left:  # nearest-neighbour construction
        nxt = min(left, key=lambda s: km(cur, s[1]))
        left.remove(nxt)
        order.append(nxt)
        cur = nxt[1]
    improved = True
    while improved:  # 2-opt refinement
        improved = False
        for i in range(len(order) - 1):
            for j in range(i + 1, len(order)):
                cand = order[:i] + order[i : j + 1][::-1] + order[j + 1 :]
                if tour_length(base, [p for _, p in cand]) + 1e-9 < tour_length(
                    base, [p for _, p in order]
                ):
                    order = cand
                    improved = True
    return (
        [i for i, _ in order],
        round(before, 1),
        round(tour_length(base, [p for _, p in order]), 1),
    )
