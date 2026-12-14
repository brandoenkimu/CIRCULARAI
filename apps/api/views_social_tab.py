"""Social tab for the mobile app. Same rules and shapes as the website (apps/social/services.py)."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from apps.accounts.models import STAFF_ROLES
from apps.social import services as S
from apps.social.models import Block, Comment, OfficialFollow, Post, Report
from .core import data, endpoint, err
from django.http import JsonResponse

U = get_user_model()


def _ok(**kw):
    return JsonResponse(kw)


def _post(request, pk):
    p = S.visible_posts(request.user).filter(pk=pk).first()
    if not p:
        raise Http404
    return p


@endpoint('GET', rate=('soc-feed', 120, 60), staff='any')
def feed(request):
    b = request.GET.get('before', '')
    rows = S.feed(request.user, request.GET.get('tab', 'foryou'), int(b) if b.isdigit() else None)
    out = {'posts': [S.post_json(request, p) for p in rows]}
    if not b and request.GET.get('tab', 'foryou') != 'following':
        out['pinned'] = [S.post_json(request, p) for p in S.pinned(request.user)]
    return JsonResponse(out)


@endpoint('GET', rate=('soc-search', 60, 60), staff='any')
def search(request):
    users = S.search_users(request.user, request.GET.get('q', ''))
    for u in users:
        if u['avatar']:
            u['avatar'] = request.build_absolute_uri(u['avatar'])
    return JsonResponse({'users': users})


@endpoint('GET', staff='any')
def official(request):
    rows = S._annotate(S.visible_posts(request.user).filter(official=True))[:30]
    out = {'profile': S.official_json(request), 'posts': [S.post_json(request, p) for p in rows],
           'staff': request.user.role in STAFF_ROLES, 'is_admin': S.is_admin(request.user), 'pending': []}
    # admins see every post waiting for approval, other staff only their own
    for x in S.pending_for(request.user):
        out['pending'].append({'id': x.pk, 'caption': x.caption, 'author': x.author.name, 'cta': x.cta_label,
                               'mine': x.author_id == request.user.pk,
                               'photos': [S._url(request, f.image) for f in x.photos.all()],
                               'created': x.created.isoformat()})
    return JsonResponse(out)


@endpoint('POST', rate=('soc-official', 20, 3600), staff=True)
def official_settings(request):
    """Admin only: change the picture and the description of the CircularAI page."""
    d = data(request)
    try:
        S.update_official(request.user, bio=d.get('bio') if 'bio' in d else None, avatar=request.FILES.get('avatar'))
    except ValidationError as e:
        return err(' '.join(e.messages), 403)
    return JsonResponse({'profile': S.official_json(request)})


@endpoint('POST', rate=('soc-review', 60, 3600), staff=True)
def review_post(request, pk):
    """Admin only: approve or reject an official post that another staff member submitted."""
    p = get_object_or_404(Post, pk=pk, official=True)
    approve = str(data(request).get('approve', '')).lower() in ('1', 'true')
    try:
        S.review_post(request.user, p, approve)
    except ValidationError as e:
        return err(' '.join(e.messages), 403)
    return _ok(ok=True, status=p.status)


@endpoint('GET', staff='any')
def profile(request, uid):
    u = get_object_or_404(U, pk=uid)
    if u.role in STAFF_ROLES or not S.can_view_user(request.user, u):
        raise Http404
    rows = S._annotate(S.visible_posts(request.user).filter(author=u, official=False))[:30]
    return JsonResponse({'profile': S.profile_json(request, u), 'posts': [S.post_json(request, p) for p in rows]})


@endpoint('GET', staff='any')
def post_detail(request, pk):
    p = _post(request, pk)
    S.count_view(request, p)
    cs = S.post_comments(p, request.user)
    return JsonResponse({'post': S.post_json(request, p), 'comments': [S.comment_json(request, c) for c in cs]})


@endpoint('POST', rate=('soc-new', 10, 3600), staff='any')
def new_post(request):
    try:
        p = S.create_post(request.user, request.POST.get('caption', ''), request.FILES.getlist('photos'),
                          request.POST.get('cta_label', ''), request.POST.get('cta_url', ''))
    except ValidationError as e:
        return err(' '.join(e.messages))
    return _ok(id=p.pk, pending=p.status == 'pending')


@endpoint('POST', staff='any')
def delete_post(request, pk):
    p = get_object_or_404(Post, pk=pk)
    if p.author_id != request.user.pk and request.user.role not in STAFF_ROLES:
        raise Http404
    p.removed = True
    p.save(update_fields=['removed'])
    return _ok(ok=True)


@endpoint('POST', rate=('soc-like', 120, 3600), staff='any')
def like(request, pk):
    p = _post(request, pk)
    on = S.toggle_like(request.user, p)
    return _ok(liked=on, likes=p.likes.count())


@endpoint('POST', rate=('soc-comment', 40, 3600), staff='any')
def comment(request, pk):
    p = _post(request, pk)
    try:
        d = data(request)
        c = S.add_comment(request.user, p, d.get('body', ''), d.get('parent'))
    except ValidationError as e:
        return err(' '.join(e.messages))
    return JsonResponse({'comment': S.comment_json(request, c)})


@endpoint('POST', rate=('soc-clike', 200, 3600), staff='any')
def like_comment(request, pk):
    c = get_object_or_404(Comment, pk=pk, removed=False)
    _post(request, c.post_id)
    on = S.toggle_comment_like(request.user, c)
    return _ok(liked=on, likes=c.likes.count())


@endpoint('POST', staff='any')
def delete_comment(request, pk):
    c = get_object_or_404(Comment, pk=pk)
    if request.user.pk not in (c.user_id, c.post.author_id) and request.user.role not in STAFF_ROLES:
        raise Http404
    S.remove_comment(c)
    return _ok(ok=True)


@endpoint('POST', rate=('soc-follow', 60, 3600))
def follow_official(request):
    """Follow or unfollow the official CircularAI page (members only)."""
    try:
        on = S.toggle_follow_official(request.user)
    except ValidationError as e:
        return err(' '.join(e.messages), 403)
    return _ok(following=on, followers=OfficialFollow.objects.count())


@endpoint('POST')
def follow(request, uid):
    u = get_object_or_404(U, pk=uid)
    if not S.can_view_user(request.user, u):
        raise Http404
    try:
        return _ok(following=S.toggle_follow(request.user, u))
    except ValidationError as e:
        return err(' '.join(e.messages))


@endpoint('POST')
def block(request, uid):
    u = get_object_or_404(U, pk=uid)
    if u.pk == request.user.pk or u.role in STAFF_ROLES:
        return err('You cannot block this account.')
    obj, made = Block.objects.get_or_create(blocker=request.user, blocked=u)
    if not made:
        obj.delete()
    return _ok(blocked=made)


@endpoint('POST', rate=('soc-report', 20, 3600), staff='any')
def report(request):
    d = data(request)
    kind, pk = d.get('kind'), str(d.get('id', ''))
    if kind not in ('post', 'comment', 'user') or not pk.isdigit():
        return err('Nothing to report.')
    kw = {'post': 'post_id', 'comment': 'comment_id', 'user': 'user_id'}[kind]
    Report.objects.create(reporter=request.user, reason=str(d.get('reason', ''))[:200] or 'Not specified', **{kw: int(pk)})
    return _ok(ok=True)


@endpoint('POST')
def settings(request):
    p = S.profile_of(request.user)
    d = data(request)
    if 'bio' in d:
        p.bio = str(d['bio']).strip()[:160]
    if 'hidden' in d:
        p.hidden = str(d['hidden']).lower() in ('1', 'true')
    try:
        if request.FILES.get('avatar'):
            p.avatar = S.clean_image(request.FILES['avatar'], square=400)
    except ValidationError as e:
        return err(' '.join(e.messages))
    p.save()
    return JsonResponse({'profile': S.profile_json(request, request.user)})
