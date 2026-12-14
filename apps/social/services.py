"""Rules and JSON shapes for the Social tab, shared by the website and the mobile API.

Privacy rules (kept in ONE place so web and app can never disagree):
  * staff accounts never get a personal profile: their posts appear as the single CircularAI page
  * a member who hid their profile, or who blocked / was blocked by the viewer, is invisible
  * no email, phone or exact position is ever shown
"""

import io
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db.models import Count, Exists, F, OuterRef, Q
from django.utils import timezone
from apps.accounts.models import STAFF_ROLES, User
from .models import Block, Comment, CommentLike, Follow, Like, OfficialFollow, OfficialPage, Post, PostPhoto, SocialProfile

MAX_PHOTOS = 4
MAX_BYTES = 6 * 1024 * 1024
OFFICIAL = {'name': 'CircularAI', 'handle': 'circularai'}
DEFAULT_BIO = ('Official CircularAI account ♻️ Turning waste into value: sorting tips, marketplace news, '
               'new features and offers from the team building a cleaner, circular Kenya.')


def official_page():
    page, made = OfficialPage.objects.get_or_create(pk=1, defaults={'bio': DEFAULT_BIO})
    return page


def is_admin(user):
    return user.is_authenticated and user.role == 'admin'


# ------------------------------------------------------------------ images
def clean_image(f, square=None, longest=1280):
    """Check an upload really is a picture, fix its rotation, drop metadata, shrink it, return a JPEG file."""
    from PIL import Image, ImageOps

    if f.size > MAX_BYTES:
        raise ValidationError('That photo is too large (6 MB at most).')
    try:
        im = Image.open(f)
        im.load()
    except Exception:
        raise ValidationError('That file is not a picture.')
    im = ImageOps.exif_transpose(im).convert('RGB')
    if square:
        im = ImageOps.fit(im, (square, square))
    else:
        im.thumbnail((longest, longest))
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=82, optimize=True)  # re-encoding also removes EXIF / GPS data
    return ContentFile(out.getvalue(), name='p.jpg')


# ------------------------------------------------------------------ who can see whom
def profile_of(user):
    p, _ = SocialProfile.objects.get_or_create(user=user)
    return p


def blocked_ids(viewer):
    """Ids the viewer must not see (either direction of a block)."""
    if not viewer or not viewer.is_authenticated:
        return set()
    rows = Block.objects.filter(Q(blocker=viewer) | Q(blocked=viewer)).values_list(
        'blocker_id', 'blocked_id'
    )
    return {i for pair in rows for i in pair} - {viewer.pk}


def can_view_user(viewer, target):
    if target.role in STAFF_ROLES or not target.is_active:
        return False
    if viewer.is_authenticated and viewer.pk == target.pk:
        return True
    if not viewer.is_authenticated:
        return False
    if target.pk in blocked_ids(viewer):
        return False
    return not profile_of(target).hidden


def visible_posts(viewer):
    """Posts this viewer may see: official ones, plus members' posts unless hidden / blocked."""
    qs = Post.objects.filter(removed=False, status='published').select_related('author', 'author__social')
    if not viewer.is_authenticated:
        return qs.filter(official=True)
    qs = qs.exclude(author_id__in=blocked_ids(viewer))
    return qs.filter(
        Q(official=True)
        | Q(author=viewer)
        | (Q(author__is_active=True, official=False) & ~Q(author__social__hidden=True))
    ).exclude(Q(official=False) & Q(author__role__in=STAFF_ROLES))


def feed(viewer, tab='foryou', before=None, size=12):
    qs = visible_posts(viewer)
    if tab == 'following' and viewer.is_authenticated:
        ids = Follow.objects.filter(follower=viewer).values_list('following_id', flat=True)
        cond = Q(author_id__in=list(ids))
        if follows_official(viewer):  # official posts appear here only for people who follow the page
            cond |= Q(official=True)
        qs = qs.filter(cond)
    if before:
        qs = qs.filter(pk__lt=before)
    return _annotate(qs)[:size]


def _annotate(qs):
    return qs.annotate(n_likes=Count('likes', distinct=True),
                       n_comments=Count('comments', filter=Q(comments__removed=False), distinct=True))


def pinned(viewer):
    return list(_annotate(visible_posts(viewer).filter(official=True))[:2])


# ------------------------------------------------------------------ JSON shapes
def _url(request, f):
    if not f:
        return None
    return request.build_absolute_uri(f.url) if request.GET.get('abs') or request.META.get(
        'HTTP_AUTHORIZATION') else f.url


def author_json(request, post_or_user, official=False):
    if official:
        pg = official_page()
        return {'id': 0, 'name': OFFICIAL['name'], 'handle': OFFICIAL['handle'], 'official': True,
                'role': 'official', 'avatar': _url(request, pg.avatar), 'area': 'Kenya'}
    u = post_or_user
    p = profile_of(u)
    return {'id': u.pk, 'name': u.name, 'handle': str(u.pk), 'official': False, 'role': u.role,
            'area': u.area, 'avatar': _url(request, p.avatar)}


def post_json(request, p):
    me = request.user
    liked = me.is_authenticated and Like.objects.filter(post=p, user=me).exists()
    return {
        'id': p.pk,
        'author': author_json(request, p.author, p.official),
        'caption': p.caption,
        'photos': [_url(request, x.image) for x in p.photos.all()],
        'likes': getattr(p, 'n_likes', None) if hasattr(p, 'n_likes') else p.likes.count(),
        'comments': getattr(p, 'n_comments', None) if hasattr(p, 'n_comments')
        else p.comments.filter(removed=False).count(),
        'views': p.views,
        'liked': bool(liked),
        'official': p.official,
        'pinned': p.official,
        'cta': {'label': p.cta_label, 'url': p.cta_url} if p.official and p.cta_url else None,
        'mine': me.is_authenticated and p.author_id == me.pk and not p.official,
        'can_delete': bool(me.is_authenticated and me.role in STAFF_ROLES),  # staff moderate every post, like on the website
        'created': p.created.isoformat(),
    }


def comment_json(request, c):
    return {'id': c.pk, 'user': author_json(request, c.user), 'body': c.body,
            'parent': c.parent_id, 'reply_to': c.reply_to.name if c.reply_to_id else None,
            'created': c.created.isoformat(),
            'mine': request.user.is_authenticated and c.user_id == request.user.pk,
            'can_delete': bool(request.user.is_authenticated and request.user.role in STAFF_ROLES),
            'likes': getattr(c, 'n_likes', None) if getattr(c, 'n_likes', None) is not None else c.likes.count(),
            'liked': bool(getattr(c, 'i_liked', None)) if hasattr(c, 'i_liked')
            else bool(request.user.is_authenticated and c.likes.filter(user=request.user).exists())}


def shop(request, u):
    """Links from a profile to that person's side of the marketplace, by role."""
    out = []
    if u.role == 'generator':
        from apps.marketplace.models import Listing
        for l in Listing.objects.filter(owner=u, status='open').select_related('material')[:6]:
            out.append({'title': f'{l.material.name} · {l.kg} kg', 'sub': l.area,
                        'url': f'/marketplace/{l.pk}/', 'kind': 'listing'})
        label = 'Open the marketplace'
    elif u.role == 'manufacturer':
        firm = getattr(u, 'firm', None)
        if firm:
            out.append({'title': firm.name, 'sub': f'Serves {firm.radius_km} km around {firm.area}',
                        'url': f'/firms/{firm.pk}/', 'kind': 'firm'})
            for pr in firm.products.filter(active=True)[:6]:
                out.append({'title': pr.name, 'sub': f'KES {pr.price:,}', 'url': f'/products/{pr.pk}/',
                            'kind': 'product'})
        label = 'Browse reusable products'
    elif u.role == 'collector':
        out.append({'title': f'Collects around {u.area}', 'sub': 'See waste ready to be picked up',
                    'url': f'/marketplace/?area={u.area}', 'kind': 'area'})
        label = 'Open the marketplace'
    else:  # buyer
        out.append({'title': f'Buys around {u.area}', 'sub': 'Recyclables available nearby',
                    'url': f'/marketplace/?area={u.area}', 'kind': 'area'})
        label = 'Open the marketplace'
    return {'label': label, 'items': out}


def profile_json(request, u):
    p = profile_of(u)
    me = request.user
    posts = visible_posts(request.user).filter(author=u, official=False)
    return {
        'id': u.pk, 'name': u.name, 'role': u.role, 'role_label': u.get_role_display(),
        'area': u.area, 'bio': p.bio, 'avatar': _url(request, p.avatar),
        'joined': u.date_joined.isoformat(),
        'followers': Follow.objects.filter(following=u).count(),
        'following': Follow.objects.filter(follower=u).count(),
        'posts': posts.count(),
        'likes': Like.objects.filter(post__in=posts).count(),
        'views': sum(posts.values_list('views', flat=True)),
        'me': me.is_authenticated and me.pk == u.pk,
        'is_following': me.is_authenticated and Follow.objects.filter(follower=me, following=u).exists(),
        'online': u.is_online,
        'shop': shop(request, u),
        'can_chat': _can_chat(me, u),
    }


def follows_official(user):
    return bool(user.is_authenticated and user.role not in STAFF_ROLES
                and OfficialFollow.objects.filter(user=user).exists())


def toggle_follow_official(user):
    """Any member can follow or unfollow the official page. Staff run the page, so they do not follow it."""
    if user.role in STAFF_ROLES:
        raise ValidationError('Staff manage this page and do not follow it.')
    obj, made = OfficialFollow.objects.get_or_create(user=user)
    if not made:
        obj.delete()
    return made


def _announce(post):
    """Tell the people who follow the official page that something new is live."""
    text = (post.caption or 'New post').strip().replace('\n', ' ')[:70]
    for u in User.objects.filter(follows_official__isnull=False, is_active=True)[:1000]:
        _notify(u, f'CircularAI: {text}', f'/social/post/{post.pk}/')


def official_json(request):
    P = Post
    return {'id': 0, 'name': OFFICIAL['name'], 'role': 'official', 'role_label': 'Official page',
            'area': 'Kenya', 'bio': official_page().bio, 'avatar': _url(request, official_page().avatar), 'followers': OfficialFollow.objects.count(), 'following': 0, 'posts': P.objects.filter(official=True, removed=False).count(),
            'likes': Like.objects.filter(post__official=True).count(),
            'views': sum(P.objects.filter(official=True).values_list('views', flat=True)),
            'me': False, 'is_following': follows_official(request.user), 'online': False,
            'can_follow': bool(request.user.is_authenticated and request.user.role not in STAFF_ROLES),
            'shop': {'label': 'Start recycling', 'items': [
                {'title': 'Scan your waste', 'sub': 'AI tells you what it is worth', 'url': '/scan/', 'kind': 'link'},
                {'title': 'Marketplace', 'sub': 'Buy and sell sorted recyclables', 'url': '/marketplace/', 'kind': 'link'},
                {'title': 'Reusable products', 'sub': 'Made from recycled material', 'url': '/products/', 'kind': 'link'}]},
            'can_chat': False, 'official': True}


def _can_chat(me, u):
    if not me.is_authenticated or me.pk == u.pk:
        return False
    try:
        from apps.chat.relations import can_chat
        return bool(can_chat(me, u))
    except Exception:
        return False


# ------------------------------------------------------------------ actions
def create_post(user, caption, files, cta_label='', cta_url=''):
    caption = (caption or '').strip()[:500]
    files = list(files)[:MAX_PHOTOS]
    if not caption and not files:
        raise ValidationError('Write something or add a photo.')
    if user.role not in STAFF_ROLES and not files:
        raise ValidationError('Add at least one photo.')
    staff = user.role in STAFF_ROLES
    if staff and cta_url and not cta_url.startswith('/'):
        raise ValidationError('The button link must be a page on this site, like /marketplace/.')
    imgs = [clean_image(f) for f in files]
    p = Post.objects.create(
        author=user, caption=caption, official=staff,
        status='published' if (not staff or user.role == 'admin') else 'pending',
        cta_label=cta_label[:30] if staff else '', cta_url=cta_url[:200] if staff else '')
    for i, im in enumerate(imgs):
        PostPhoto.objects.create(post=p, image=im, position=i)
    if p.status == 'pending':  # tell every admin there is something to approve
        for a in User.objects.filter(role='admin', is_active=True):
            _notify(a, f'{user.name} wants to post on the CircularAI page', '/social/circularai/#review')
    else:
        if staff:
            _announce(p)
    return p


def pending_for(user):
    """Official posts waiting for approval: all of them for admins, the person's own for other staff."""
    if user.role not in STAFF_ROLES:
        return []
    qs = Post.objects.filter(official=True, status='pending', removed=False).select_related('author')
    if user.role != 'admin':
        qs = qs.filter(author=user)
    return list(qs.order_by('created'))


def review_post(admin, post, approve):
    if admin.role != 'admin' or post.status != 'pending':
        raise ValidationError('Only an admin can review a waiting post.')
    post.status = 'published' if approve else 'rejected'
    post.save(update_fields=['status'])
    if approve:
        _announce(post)
    if post.author_id != admin.pk:
        _notify(post.author, 'Your CircularAI post was ' + ('approved and is live' if approve else 'not approved'),
                '/social/circularai/')


def update_official(admin, bio=None, avatar=None):
    if admin.role != 'admin':
        raise ValidationError('Only an admin can edit the official page.')
    pg = official_page()
    if bio is not None:
        pg.bio = bio.strip()[:300]
    if avatar:
        pg.avatar = clean_image(avatar, square=400)
    pg.save()
    return pg


def set_avatar(user, f):
    p = profile_of(user)
    p.avatar = clean_image(f, square=400)
    p.save(update_fields=['avatar'])
    return p


def count_view(request, post):
    """One view per person per post per 6 hours (guests are counted by address)."""
    who = request.user.pk if request.user.is_authenticated else request.META.get('REMOTE_ADDR', '?')
    if request.user.is_authenticated and request.user.pk == post.author_id:
        return
    if cache.add(f'sv:{post.pk}:{who}', 1, 6 * 3600):
        Post.objects.filter(pk=post.pk).update(views=F('views') + 1)
        post.views += 1


def toggle_like(user, post):
    obj, made = Like.objects.get_or_create(post=post, user=user)
    if not made:
        obj.delete()
    elif post.author_id != user.pk and not post.official:
        _notify(post.author, f'{user.name} liked your post', f'/social/post/{post.pk}/')
    return made


def toggle_comment_like(user, comment):
    obj, made = CommentLike.objects.get_or_create(comment=comment, user=user)
    if not made:
        obj.delete()
    elif comment.user_id != user.pk:
        _notify(comment.user, f'{user.name} liked your comment', f'/social/post/{comment.post_id}/')
    return made


def add_comment(user, post, body, parent_id=None):
    body = (body or '').strip()[:300]
    if not body:
        raise ValidationError('Write a comment first.')
    parent = reply_to = None
    if parent_id:
        target = Comment.objects.filter(pk=parent_id, post=post, removed=False).select_related('user').first()
        if not target:
            raise ValidationError('That comment is no longer there.')
        if target.user_id in blocked_ids(user):
            raise ValidationError('You cannot reply to this comment.')
        parent = target.parent or target  # replies stay one level deep
        reply_to = target.user
    c = Comment.objects.create(post=post, user=user, body=body, parent=parent, reply_to=reply_to)
    if reply_to and reply_to.pk != user.pk:
        _notify(reply_to, f'{user.name} replied: {body[:60]}', f'/social/post/{post.pk}/')
    elif post.author_id != user.pk and not post.official:
        _notify(post.author, f'{user.name} commented: {body[:60]}', f'/social/post/{post.pk}/')
    return c


def post_comments(post, viewer):
    """Visible comments of a post, oldest first. People the viewer blocked (or who blocked them) are left out."""
    hide = blocked_ids(viewer)
    qs = post.comments.filter(removed=False).exclude(user_id__in=hide).select_related('user', 'reply_to')
    qs = qs.annotate(n_likes=Count('likes', distinct=True))
    if viewer.is_authenticated:
        qs = qs.annotate(i_liked=Exists(CommentLike.objects.filter(comment=OuterRef('pk'), user=viewer)))
    return qs


def remove_comment(c):
    c.removed = True
    c.save(update_fields=['removed'])
    c.replies.update(removed=True)  # replies go with their comment


def toggle_follow(user, target):
    if user.pk == target.pk:
        raise ValidationError('You cannot follow yourself.')
    obj, made = Follow.objects.get_or_create(follower=user, following=target)
    if not made:
        obj.delete()
    else:
        _notify(target, f'{user.name} started following you', f'/social/u/{user.pk}/')
    return made


def _notify(user, title, url):
    try:
        from apps.core.audit import notify
        notify(user, title, '', url)
    except Exception:
        pass


def search_users(viewer, q, limit=20):
    """Find members by name or area. Staff and hidden or blocked people never appear; no emails are searched."""
    q = (q or '').strip()
    if len(q) < 2:
        return []
    qs = (User.objects.filter(is_active=True).exclude(role__in=STAFF_ROLES).exclude(pk=viewer.pk)
          .exclude(pk__in=blocked_ids(viewer)).exclude(social__hidden=True)
          .filter(Q(name__icontains=q) | Q(area__icontains=q)).select_related('social')[:limit])
    mine = set(Follow.objects.filter(follower=viewer).values_list('following_id', flat=True))
    return [dict(author_json_req(u), followers=Follow.objects.filter(following=u).count(),
                 is_following=u.pk in mine, role_label=u.get_role_display()) for u in qs]


def author_json_req(u):
    p = profile_of(u)
    return {'id': u.pk, 'name': u.name, 'role': u.role, 'area': u.area, 'official': False,
            'avatar': p.avatar.url if p.avatar else None}
