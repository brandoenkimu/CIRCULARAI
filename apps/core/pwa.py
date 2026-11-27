from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme


def service_worker(request):
    p = settings.BASE_DIR / 'static' / 'sw.js'
    if not p.exists():
        raise Http404
    r = HttpResponse(p.read_text(), content_type='application/javascript')
    r['Service-Worker-Allowed'] = '/'
    r['Cache-Control'] = 'no-cache'
    return r


def manifest(request):
    p = settings.BASE_DIR / 'static' / 'manifest.webmanifest'
    if not p.exists():
        raise Http404
    return HttpResponse(p.read_text(), content_type='application/manifest+json')


def offline(request):
    return render(request, 'offline.html')


def set_language(request, code):
    nxt = request.GET.get('next', '/')
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = '/'
    r = redirect(nxt)
    if code in ('en', 'sw'):
        r.set_cookie('lang', code, max_age=365 * 24 * 3600, samesite='Lax')
    return r
