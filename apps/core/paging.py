"""One small helper so every long list pages the same way (and keeps its filters in the links)."""

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator


def paginate(request, seq, per=20, param='page'):
    """Returns a Page for ?<param>=n. The page carries `.param`, `.qs` (other query args, ready for a link),
    and `.window` (page numbers to show, with None for gaps) for templates/partials/pager.html."""
    p = Paginator(seq, per)
    try:
        page = p.page(request.GET.get(param, 1))
    except (PageNotAnInteger, EmptyPage):
        page = p.page(1 if not request.GET.get(param, '').isdigit() or int(request.GET.get(param)) < 1 else p.num_pages)
    q = request.GET.copy()
    q.pop(param, None)
    page.param = param
    page.qs = q.urlencode()
    n, cur = p.num_pages, page.number
    nums = sorted({1, n, cur - 1, cur, cur + 1} & set(range(1, n + 1)) | ({2} if cur <= 3 and n >= 2 else set()) | ({n - 1} if cur >= n - 2 and n >= 2 else set()))
    win, last = [], 0
    for x in nums:
        if x - last > 1:
            win.append(None)
        win.append(x)
        last = x
    page.window = win
    return page
