"""Website pages and small JSON actions for the Social tab (session sign-in, CSRF-protected)."""

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.accounts.models import STAFF_ROLES
from apps.core.ratelimit import limit
from . import services as S
from .models import Block, Comment, Post, Report

U = get_user_model()


def _bad(e, code=400):
    return JsonResponse({'error': ' '.join(e.messages) if hasattr(e, 'messages') else str(e)}, status=code)


def _post_or_404(request, pk):
    p = S.visible_posts(request.user).filter(pk=pk).first()
    if not p:
        raise Http404
    return p


def _page(request, tab='foryou'):
    posts = S.feed(request.user, tab)
    return {'pinned': S.pinned(request.user) if tab != 'following' else [], 'posts': list(posts)}


def home(request):
    tab = request.GET.get('tab', 'foryou')
    d = _page(request, tab)
    items = [S.post_json(request, p) for p in d['pinned'] + [x for x in d['posts'] if x not in d['pinned']]]
    return render(request, 'social/home.html', {'tab': tab, 'items': items, 'guest': not request.user.is_authenticated,
                                                'staff': request.user.is_authenticated and request.user.role in STAFF_ROLES})


def feed_json(request):
    before = request.GET.get('before')
    rows = S.feed(request.user, request.GET.get('tab', 'foryou'), int(before) if before and before.isdigit() else None)
    return JsonResponse({'posts': [S.post_json(request, p) for p in rows]})


def official(request):
    posts = S._annotate(S.visible_posts(request.user).filter(official=True))[:30]
    pend = []
    if request.user.is_authenticated:
        for x in S.pending_for(request.user):
            pend.append({'id': x.pk, 'caption': x.caption, 'author': x.author.name, 'cta': x.cta_label,
                         'photos': [f.image.url for f in x.photos.all()], 'created': x.created})
    return render(request, 'social/profile.html', {
        'p': S.official_json(request), 'items': [S.post_json(request, x) for x in posts], 'official': True,
        'pending': pend, 'is_admin': S.is_admin(request.user)})


@login_required
def profile(request, uid):
    u = get_object_or_404(U, pk=uid)
    if u.role in STAFF_ROLES:
        return redirect('social-official')
    if not S.can_view_user(request.user, u):
        raise Http404
    posts = S._annotate(S.visible_posts(request.user).filter(author=u, official=False))[:30]
    return render(request, 'social/profile.html', {'p': S.profile_json(request, u),
                                                   'items': [S.post_json(request, x) for x in posts], 'official': False})


@login_required
@limit('social-search', 60, 60)
def search(request):
    return JsonResponse({'users': S.search_users(request.user, request.GET.get('q', ''))})


@login_required
def me(request):
    if request.user.role in STAFF_ROLES:
        return redirect('social-official')
    return redirect('social-profile', uid=request.user.pk)


@login_required
def post_page(request, pk):
    p = _post_or_404(request, pk)
    S.count_view(request, p)
    return render(request, 'social/post.html', {'post_id': p.pk, 'items': [S.post_json(request, p)],
                                                'comments': [S.comment_json(request, c) for c in S.post_comments(p, request.user)]})


# ------------------------------------------------------------ actions
@login_required
@require_POST
@limit('social-post', 10, 3600)
def new_post(request):
    try:
        p = S.create_post(request.user, request.POST.get('caption', ''), request.FILES.getlist('photos'),
                          request.POST.get('cta_label', ''), request.POST.get('cta_url', ''))
    except ValidationError as e:
        return _bad(e)
    return JsonResponse({'id': p.pk, 'pending': p.status == 'pending'})


@login_required
@require_POST
def delete_post(request, pk):
    p = get_object_or_404(Post, pk=pk)
    if p.author_id != request.user.pk and request.user.role not in STAFF_ROLES:
        raise Http404
    p.removed = True
    p.save(update_fields=['removed'])
    return JsonResponse({'ok': True})


@login_required
@require_POST
@limit('social-like', 120, 3600)
def like(request, pk):
    p = _post_or_404(request, pk)
    on = S.toggle_like(request.user, p)
    return JsonResponse({'liked': on, 'likes': p.likes.count()})


@login_required
@require_POST
@limit('social-comment', 40, 3600)
def comment(request, pk):
    p = _post_or_404(request, pk)
    try:
        c = S.add_comment(request.user, p, request.POST.get('body', ''), request.POST.get('parent') or None)
    except ValidationError as e:
        return _bad(e)
    return JsonResponse({'comment': S.comment_json(request, c)})


@login_required
@require_POST
@limit('social-clike', 200, 3600)
def like_comment(request, pk):
    c = get_object_or_404(Comment, pk=pk, removed=False)
    _post_or_404(request, c.post_id)  # the comment must be on a post this person can see
    on = S.toggle_comment_like(request.user, c)
    return JsonResponse({'liked': on, 'likes': c.likes.count()})


@login_required
@require_POST
def delete_comment(request, pk):
    c = get_object_or_404(Comment, pk=pk)
    if request.user.pk not in (c.user_id, c.post.author_id) and request.user.role not in STAFF_ROLES:
        raise Http404
    S.remove_comment(c)
    return JsonResponse({'ok': True})


@login_required
@require_POST
def follow_official(request):
    try:
        on = S.toggle_follow_official(request.user)
    except ValidationError as e:
        return _bad(e, 403)
    return JsonResponse({'following': on})


@login_required
@require_POST
def follow(request, uid):
    u = get_object_or_404(U, pk=uid)
    if not S.can_view_user(request.user, u):
        raise Http404
    try:
        on = S.toggle_follow(request.user, u)
    except ValidationError as e:
        return _bad(e)
    return JsonResponse({'following': on})


@login_required
@require_POST
def block(request, uid):
    u = get_object_or_404(U, pk=uid)
    if u.pk == request.user.pk or u.role in STAFF_ROLES:
        return JsonResponse({'error': 'You cannot block this account.'}, status=400)
    obj, made = Block.objects.get_or_create(blocker=request.user, blocked=u)
    if not made:
        obj.delete()
    return JsonResponse({'blocked': made})


@login_required
@require_POST
@limit('social-report', 20, 3600)
def report(request):
    kind, pk = request.POST.get('kind'), request.POST.get('id', '')
    reason = request.POST.get('reason', '').strip()[:200] or 'Not specified'
    if kind not in ('post', 'comment', 'user') or not pk.isdigit():
        return JsonResponse({'error': 'Nothing to report.'}, status=400)
    kw = {'post': 'post_id', 'comment': 'comment_id', 'user': 'user_id'}[kind]
    Report.objects.create(reporter=request.user, reason=reason, **{kw: int(pk)})
    return JsonResponse({'ok': True})


@login_required
@require_POST
def settings_update(request):
    if request.user.role in STAFF_ROLES:
        raise Http404
    p = S.profile_of(request.user)
    if 'bio' in request.POST:
        p.bio = request.POST['bio'].strip()[:160]
    if 'hidden' in request.POST:
        p.hidden = request.POST['hidden'] == '1'
    try:
        if request.FILES.get('avatar'):
            p.avatar = S.clean_image(request.FILES['avatar'], square=400)
    except ValidationError as e:
        return _bad(e)
    p.save()
    return JsonResponse({'ok': True, 'avatar': p.avatar.url if p.avatar else None})


@login_required
@require_POST
def review(request, pk):
    p = get_object_or_404(Post, pk=pk, official=True)
    try:
        S.review_post(request.user, p, request.POST.get('action') == 'approve')
    except ValidationError as e:
        return _bad(e, 403)
    return JsonResponse({'ok': True})


@login_required
@require_POST
def official_settings(request):
    try:
        S.update_official(request.user, request.POST.get('bio'), request.FILES.get('avatar'))
    except ValidationError as e:
        return _bad(e, 403)
    return JsonResponse({'ok': True})
