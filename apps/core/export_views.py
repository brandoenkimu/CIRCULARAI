"""Download a report as Excel, PDF or CSV. The website uses /export/<key>/ (signed-in session);
the app asks the API for a short-lived signed link and opens it in the phone's browser."""

from django.contrib.auth import get_user_model
from django.core import signing
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_GET
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .audit import audit
from .report_data import REPORTS
from .reports import respond

FORMATS = ('xlsx', 'pdf', 'csv')
SALT = 'ca-export'
LINK_SECONDS = 300


def build(user, key, fmt, request=None):
    if key not in REPORTS:
        raise Http404
    roles, fn, label = REPORTS[key]
    if user.role not in roles:
        raise PermissionDenied
    fmt = fmt if fmt in FORMATS else 'xlsx'
    rep = fn(user)
    if request is not None:
        audit(request, 'report.exported', f'{key} {fmt}')
    return respond(rep, fmt)


@login_required
@require_GET
def export_report(request, key):
    return build(request.user, key, request.GET.get('fmt', 'xlsx'), request)


def make_link(request, user, key, fmt):
    token = signing.dumps({'u': user.pk, 'k': key, 'f': fmt}, salt=SALT)
    return request.build_absolute_uri(f'/export/dl/{token}/')


@require_GET
def export_download(request, token):
    """Opened by the app in the phone's browser: valid for five minutes, one user, one report."""
    try:
        d = signing.loads(token, salt=SALT, max_age=LINK_SECONDS)
    except signing.BadSignature:
        return HttpResponse('This download link has expired. Go back to the app and try again.', status=410)
    user = get_user_model().objects.filter(pk=d['u'], is_active=True).first()
    if user is None:
        raise Http404
    request.user = user
    return build(user, d['k'], d['f'], request)
