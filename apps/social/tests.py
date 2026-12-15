import io
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from apps.accounts.models import User
from .models import Block, Comment, Post, SocialProfile


def png(name='a.png'):
    b = io.BytesIO()
    Image.new('RGB', (40, 30), 'green').save(b, 'PNG')
    return SimpleUploadedFile(name, b.getvalue(), 'image/png')


class SocialTests(TestCase):
    def setUp(self):
        mk = lambda e, r: User.objects.create_user(e, 'pw12345678', name=e.split('@')[0], role=r)
        self.a, self.b = mk('ann@x.com', 'generator'), mk('bob@x.com', 'collector')
        self.staff = mk('sam@x.com', 'support')

    def post(self, user, **kw):
        self.client.force_login(user)
        return self.client.post('/social/new/', {'caption': 'hello', 'photos': png(), **kw})

    def test_member_needs_photo(self):
        self.client.force_login(self.a)
        r = self.client.post('/social/new/', {'caption': 'x'})
        self.assertEqual(r.status_code, 400)

    def test_post_and_feed_and_view_count(self):
        self.assertEqual(self.post(self.a).status_code, 200)
        p = Post.objects.get()
        self.client.force_login(self.b)
        self.assertContains(self.client.get('/social/'), 'feed')
        self.client.get(f'/social/post/{p.pk}/')
        self.client.get(f'/social/post/{p.pk}/')  # same person, counted once
        p.refresh_from_db()
        self.assertEqual(p.views, 1)
        self.assertEqual(p.photos.count(), 1)

    def test_staff_has_no_personal_profile_and_posts_are_official(self):
        self.client.force_login(self.a)
        r = self.client.get(f'/social/u/{self.staff.pk}/')
        self.assertRedirects(r, '/social/circularai/', fetch_redirect_response=False)
        self.post(self.staff, cta_label='Scan', cta_url='/scan/')
        p = Post.objects.get()
        self.assertTrue(p.official)
        self.assertEqual(p.cta_url, '/scan/')
        r = self.client.post('/social/new/', {'caption': 'x', 'cta_url': 'http://evil'})
        self.client.force_login(self.staff)
        r = self.client.post('/social/new/', {'caption': 'x', 'cta_url': 'http://evil.com'})
        self.assertEqual(r.status_code, 400)

    def test_hidden_and_blocked_profiles(self):
        self.post(self.a)
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(f'/social/u/{self.a.pk}/').status_code, 200)
        p = SocialProfile.objects.get(user=self.a)
        p.hidden = True
        p.save()
        self.assertEqual(self.client.get(f'/social/u/{self.a.pk}/').status_code, 404)
        p.hidden = False
        p.save()
        Block.objects.create(blocker=self.a, blocked=self.b)  # blocked either way
        self.assertEqual(self.client.get(f'/social/u/{self.a.pk}/').status_code, 404)
        self.assertEqual(self.client.get('/social/feed/').json()['posts'], [])

    def test_guest_sees_only_official(self):
        self.post(self.a)
        self.post(User.objects.create_user('boss@x.com', 'pw12345678', name='Boss', role='admin'))
        self.client.logout()
        ids = [x['official'] for x in self.client.get('/social/feed/').json()['posts']]
        self.assertEqual(ids, [True])
        self.assertEqual(self.client.get(f'/social/u/{self.a.pk}/').status_code, 302)

    def test_like_comment_follow_report(self):
        self.post(self.a)
        p = Post.objects.get()
        self.client.force_login(self.b)
        self.assertEqual(self.client.post(f'/social/post/{p.pk}/like/').json()['likes'], 1)
        self.assertEqual(self.client.post(f'/social/post/{p.pk}/like/').json()['likes'], 0)
        r = self.client.post(f'/social/post/{p.pk}/comment/', {'body': 'nice <b>one</b>'})
        self.assertEqual(r.json()['comment']['body'], 'nice <b>one</b>')  # stored as text, escaped on display
        self.assertTrue(self.client.post(f'/social/u/{self.a.pk}/follow/').json()['following'])
        self.assertEqual(self.client.post(f'/social/u/{self.b.pk}/follow/').status_code, 400)
        self.assertTrue(self.client.post('/social/report/', {'kind': 'post', 'id': p.pk, 'reason': 'spam'}).json()['ok'])

    def test_avatar_and_non_image(self):
        self.client.force_login(self.a)
        r = self.client.post('/social/settings/', {'bio': 'hi', 'avatar': png()})
        self.assertTrue(r.json()['avatar'])
        bad = SimpleUploadedFile('x.png', b'not an image', 'image/png')
        self.assertEqual(self.client.post('/social/settings/', {'avatar': bad}).status_code, 400)

    def test_profile_shop_links_by_role(self):
        self.post(self.b)
        self.client.force_login(self.a)
        html = self.client.get(f'/social/u/{self.b.pk}/').content.decode()
        self.assertIn('/marketplace/?area=', html)


class SocialApiTests(TestCase):
    def test_api_flow(self):
        from apps.api.models import ApiToken
        a = User.objects.create_user('a@x.com', 'pw12345678', name='A', role='buyer')
        b = User.objects.create_user('b@x.com', 'pw12345678', name='B', role='generator')
        ta, tb = ApiToken.issue(a), ApiToken.issue(b)
        H = lambda t: {'HTTP_AUTHORIZATION': f'Bearer {t}'}
        r = self.client.post('/api/v1/social/post/new/', {'caption': 'c', 'photos': png()}, **H(tb))
        pid = r.json()['id']
        d = self.client.get(f'/api/v1/social/post/{pid}/', **H(ta)).json()
        self.assertTrue(d['post']['photos'][0].startswith('http'))
        self.assertEqual(self.client.post(f'/api/v1/social/post/{pid}/like/', **H(ta)).json()['likes'], 1)
        self.assertEqual(self.client.get(f'/api/v1/social/u/{b.pk}/', **H(ta)).json()['profile']['role'], 'generator')
        self.assertEqual(self.client.get('/api/v1/social/feed/').status_code, 401)


class SearchTests(TestCase):
    def test_search_hides_staff_hidden_blocked_and_self(self):
        mk = lambda e, r, n: User.objects.create_user(e, 'pw12345678', name=n, role=r)
        me = mk('me@x.com', 'buyer', 'Me Person')
        a, h, bl, st = mk('a@x.com', 'generator', 'Zed Alpha'), mk('h@x.com', 'generator', 'Zed Hidden'), \
            mk('b@x.com', 'generator', 'Zed Blocked'), mk('s@x.com', 'support', 'Zed Staff')
        SocialProfile.objects.create(user=h, hidden=True)
        Block.objects.create(blocker=me, blocked=bl)
        self.client.force_login(me)
        names = [u['name'] for u in self.client.get('/social/search/?q=zed').json()['users']]
        self.assertEqual(names, ['Zed Alpha'])
        self.assertEqual(self.client.get('/social/search/?q=z').json()['users'], [])
        self.assertTrue(self.client.get('/social/search/?q=zed').json()['users'][0]['id'] == a.pk)


class ReplyTests(TestCase):
    def test_replies_are_one_level_and_notify(self):
        a = User.objects.create_user('ra@x.com', 'pw12345678', name='A', role='generator')
        b = User.objects.create_user('rb@x.com', 'pw12345678', name='B', role='collector')
        c = User.objects.create_user('rc@x.com', 'pw12345678', name='C', role='buyer')
        self.client.force_login(a)
        self.client.post('/social/new/', {'caption': 'x', 'photos': png()})
        pid = Post.objects.get().pk
        self.client.force_login(b)
        top = self.client.post(f'/social/post/{pid}/comment/', {'body': 'top'}).json()['comment']['id']
        self.client.force_login(c)
        r1 = self.client.post(f'/social/post/{pid}/comment/', {'body': 'hi', 'parent': top}).json()['comment']
        self.assertEqual((r1['parent'], r1['reply_to']), (top, 'B'))
        self.client.force_login(b)
        r2 = self.client.post(f'/social/post/{pid}/comment/', {'body': 'yo', 'parent': r1['id']}).json()['comment']
        self.assertEqual((r2['parent'], r2['reply_to']), (top, 'C'))  # reply to a reply stays under the top comment
        bad = self.client.post(f'/social/post/{pid}/comment/', {'body': 'z', 'parent': 99999})
        self.assertEqual(bad.status_code, 400)
        self.client.post(f'/social/comment/{top}/delete/')
        self.assertEqual(Comment.objects.filter(removed=False).count(), 0)  # replies leave with the comment


class OfficialApprovalTests(TestCase):
    def setUp(self):
        mk = lambda e, r: User.objects.create_user(e, 'pw12345678', name=e.split('@')[0], role=r)
        self.admin, self.sup, self.gen = mk('adm@x.com', 'admin'), mk('sup@x.com', 'support'), mk('gen@x.com', 'generator')

    def test_admin_posts_directly_other_staff_need_approval(self):
        from apps.core.models import Notification
        self.client.force_login(self.admin)
        r = self.client.post('/social/new/', {'caption': 'live', 'photos': png()}).json()
        self.assertFalse(r['pending'])
        self.client.force_login(self.sup)
        r = self.client.post('/social/new/', {'caption': 'draft', 'photos': png()}).json()
        self.assertTrue(r['pending'])
        self.assertTrue(Notification.objects.filter(user=self.admin, title__contains='wants to post').exists())
        self.client.force_login(self.gen)
        texts = [p['caption'] for p in self.client.get('/social/feed/').json()['posts']]
        self.assertEqual(texts, ['live'])  # the draft is not visible yet
        pid = Post.objects.get(caption='draft').pk
        self.client.force_login(self.sup)
        self.assertEqual(self.client.post(f'/social/post/{pid}/review/', {'action': 'approve'}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertTrue(self.client.get('/social/circularai/').context['pending'])
        self.assertTrue(self.client.post(f'/social/post/{pid}/review/', {'action': 'approve'}).json()['ok'])
        self.assertTrue(Notification.objects.filter(user=self.sup, title__contains='approved').exists())
        self.client.force_login(self.gen)
        self.assertEqual(len(self.client.get('/social/feed/').json()['posts']), 2)

    def test_only_admin_edits_official_page(self):
        self.client.force_login(self.sup)
        self.assertEqual(self.client.post('/social/official/settings/', {'bio': 'x'}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertTrue(self.client.post('/social/official/settings/', {'bio': 'New bio', 'avatar': png()}).json()['ok'])
        self.client.force_login(self.gen)
        html = self.client.get('/social/circularai/').content.decode()
        self.assertIn('New bio', html)
        self.assertIn('/media/avatars/', html + str(self.client.get('/social/feed/').content))


class StaffAppSocialTests(TestCase):
    """What admins and other staff can do with the official page from the mobile app."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)
        from apps.api.models import ApiToken
        mk = lambda e, r: User.objects.create_user(e, 'pw12345678', name=e.split('@')[0], role=r)
        self.admin, self.sup, self.gen = mk('adm@x.com', 'admin'), mk('sup@x.com', 'support'), mk('gen@x.com', 'generator')
        self.T = {u.role: ApiToken.issue(u) for u in (self.admin, self.sup, self.gen)}

    def H(self, role):
        return {'HTTP_AUTHORIZATION': f'Bearer {self.T[role]}'}

    def test_staff_tool_listed_for_every_staff_role(self):
        from apps.api.views_staff import TOOLS
        for role in ('support', 'developer', 'maintenance', 'analyst', 'hr', 'admin'):
            self.assertIn('social', TOOLS[role])
            self.assertIn('community', TOOLS[role])

    def test_post_approve_and_notify_from_app(self):
        from apps.core.models import Notification
        r = self.client.post('/api/v1/social/post/new/', {'caption': 'offer', 'photos': png(),
                             'cta_label': 'Shop', 'cta_url': '/marketplace/'}, **self.H('support')).json()
        self.assertTrue(r['pending'])
        pid = r['id']
        # the author sees their own waiting post, a member sees nothing
        d = self.client.get('/api/v1/social/official/', **self.H('support')).json()
        self.assertTrue(d['staff'] and not d['is_admin'])
        self.assertEqual([x['id'] for x in d['pending']], [pid])
        self.assertEqual(self.client.get('/api/v1/social/official/', **self.H('generator')).json()['pending'], [])
        # only an admin can approve
        self.assertEqual(self.client.post(f'/api/v1/social/post/{pid}/review/', {'approve': True}, content_type='application/json',
                                          **self.H('support')).status_code, 403)
        d = self.client.get('/api/v1/social/official/', **self.H('admin')).json()
        self.assertTrue(d['is_admin'])
        self.assertEqual(d['pending'][0]['author'], 'sup')
        r = self.client.post(f'/api/v1/social/post/{pid}/review/', {'approve': True}, content_type='application/json',
                             **self.H('admin'))
        self.assertEqual(r.json()['status'], 'published')
        self.assertTrue(Notification.objects.filter(user=self.sup, title__contains='approved').exists())
        d = self.client.get('/api/v1/social/official/', **self.H('generator')).json()
        self.assertEqual([p['caption'] for p in d['posts']], ['offer'])
        self.assertFalse(d['posts'][0]['can_delete'])

    def test_admin_edits_page_and_staff_removes_post(self):
        self.assertEqual(self.client.post('/api/v1/social/official/settings/', {'bio': 'x'}, **self.H('support')).status_code, 403)
        r = self.client.post('/api/v1/social/official/settings/', {'bio': 'Fresh bio', 'avatar': png()}, **self.H('admin'))
        self.assertEqual(r.json()['profile']['bio'], 'Fresh bio')
        pid = self.client.post('/api/v1/social/post/new/', {'caption': 'x', 'photos': png()}, **self.H('admin')).json()['id']
        d = self.client.get('/api/v1/social/official/', **self.H('support')).json()
        self.assertTrue(d['posts'][0]['can_delete'])
        self.assertEqual(self.client.post(f'/api/v1/social/post/{pid}/delete/', **self.H('generator')).status_code, 404)
        self.assertTrue(self.client.post(f'/api/v1/social/post/{pid}/delete/', **self.H('support')).json()['ok'])

    def test_staff_browse_and_moderate_member_posts_in_app(self):
        pid = self.client.post('/api/v1/social/post/new/', {'caption': 'member post', 'photos': png()}, **self.H('generator')).json()['id']
        cid = self.client.post(f'/api/v1/social/post/{pid}/comment/', {'body': 'rude'}, content_type='application/json',
                               **self.H('generator')).json()['comment']['id']
        d = self.client.get('/api/v1/social/feed/', **self.H('support')).json()
        self.assertEqual([p['caption'] for p in d['posts']], ['member post'])
        self.assertTrue(d['posts'][0]['can_delete'])
        # staff can open a member's profile, search, and see the comment with a delete right
        self.assertEqual(self.client.get(f'/api/v1/social/u/{self.gen.pk}/', **self.H('support')).status_code, 200)
        self.assertEqual(self.client.get('/api/v1/social/search/?q=gen', **self.H('support')).status_code, 200)
        c = self.client.get(f'/api/v1/social/post/{pid}/', **self.H('support')).json()['comments'][0]
        self.assertTrue(c['can_delete'])
        self.assertTrue(self.client.post(f'/api/v1/social/comment/{cid}/delete/', **self.H('support')).json()['ok'])
        self.assertTrue(self.client.post(f'/api/v1/social/post/{pid}/delete/', **self.H('support')).json()['ok'])
        # members never get the staff right
        d = self.client.get('/api/v1/social/feed/', **self.H('generator')).json()
        self.assertEqual(d['posts'], [])


class FollowOfficialTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)
        from apps.api.models import ApiToken
        mk = lambda e, r: User.objects.create_user(e, 'pw12345678', name=e.split('@')[0], role=r)
        self.admin, self.gen, self.buy = mk('adm@x.com', 'admin'), mk('gen@x.com', 'generator'), mk('buy@x.com', 'buyer')
        self.tok = ApiToken.issue(self.gen)

    def test_member_follows_and_unfollows_on_web(self):
        self.client.force_login(self.gen)
        html = self.client.get('/social/circularai/').content.decode()
        self.assertIn('id="followBtn"', html)
        self.assertTrue(self.client.post('/social/circularai/follow/').json()['following'])
        self.assertIn('Following', self.client.get('/social/circularai/').content.decode())
        self.assertEqual(self.client.get('/social/circularai/').context['p']['followers'], 1)
        self.assertFalse(self.client.post('/social/circularai/follow/').json()['following'])
        self.assertEqual(self.client.get('/social/circularai/').context['p']['followers'], 0)

    def test_staff_cannot_follow_and_see_no_button(self):
        self.client.force_login(self.admin)
        self.assertNotIn('id="followBtn"', self.client.get('/social/circularai/').content.decode())
        self.assertEqual(self.client.post('/social/circularai/follow/').status_code, 403)

    def test_app_follow_feed_and_announcement(self):
        from apps.core.models import Notification
        H = {'HTTP_AUTHORIZATION': f'Bearer {self.tok}'}
        d = self.client.get('/api/v1/social/official/', **H).json()
        self.assertTrue(d['profile']['can_follow'])
        self.assertFalse(d['profile']['is_following'])
        # not following: the official post is not in the Following tab
        self.client.force_login(self.admin)
        self.client.post('/social/new/', {'caption': 'before', 'photos': png()})
        self.assertEqual(self.client.get('/api/v1/social/feed/?tab=following', **H).json()['posts'], [])
        r = self.client.post('/api/v1/social/official/follow/', **H).json()
        self.assertTrue(r['following'])
        self.assertEqual(r['followers'], 1)
        self.assertEqual([p['caption'] for p in self.client.get('/api/v1/social/feed/?tab=following', **H).json()['posts']], ['before'])
        # a new official post notifies followers only
        self.client.force_login(self.admin)
        self.client.post('/social/new/', {'caption': 'big news', 'photos': png()})
        self.assertTrue(Notification.objects.filter(user=self.gen, title__contains='big news').exists())
        self.assertFalse(Notification.objects.filter(user=self.buy, title__contains='big news').exists())
        self.assertFalse(self.client.post('/api/v1/social/official/follow/', **H).json()['following'])


class CommentLikeTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.addCleanup(cache.clear)  # rate-limit counters live in the cache and must not leak into other tests
        from apps.api.models import ApiToken
        mk = lambda e, r: User.objects.create_user(e, 'pw12345678', name=e.split('@')[0], role=r)
        self.a, self.b, self.sup = mk('a@x.com', 'generator'), mk('b@x.com', 'buyer'), mk('s@x.com', 'support')
        self.client.force_login(self.a)
        self.pid = self.client.post('/social/new/', {'caption': 'hi', 'photos': png()}).json()['id']
        self.cid = self.client.post(f'/social/post/{self.pid}/comment/', {'body': 'nice'}).json()['comment']['id']
        self.tb = ApiToken.issue(self.b)

    def test_like_unlike_and_notify_on_web(self):
        from apps.core.models import Notification
        self.client.force_login(self.b)
        r = self.client.post(f'/social/comment/{self.cid}/like/').json()
        self.assertEqual((r['liked'], r['likes']), (True, 1))
        self.assertTrue(Notification.objects.filter(user=self.a, title__contains='liked your comment').exists())
        c = self.client.get(f'/social/post/{self.pid}/').context
        r = self.client.post(f'/social/comment/{self.cid}/like/').json()
        self.assertEqual((r['liked'], r['likes']), (False, 0))

    def test_comment_json_has_counts_for_the_app(self):
        H = {'HTTP_AUTHORIZATION': f'Bearer {self.tb}'}
        self.assertTrue(self.client.post(f'/api/v1/social/comment/{self.cid}/like/', **H).json()['liked'])
        c = self.client.get(f'/api/v1/social/post/{self.pid}/', **H).json()['comments'][0]
        self.assertEqual((c['likes'], c['liked']), (1, True))
        # another person sees the count but is not marked as having liked
        self.client.force_login(self.a)
        d = self.client.get(f'/social/post/{self.pid}/').content.decode()
        self.assertIn('"likes": 1', d.replace('"likes":1', '"likes": 1'))

    def test_removed_comment_cannot_be_liked(self):
        self.client.force_login(self.a)
        self.client.post(f'/social/comment/{self.cid}/delete/')
        self.client.force_login(self.b)
        self.assertEqual(self.client.post(f'/social/comment/{self.cid}/like/').status_code, 404)


class MessageButtonTests(TestCase):
    def test_message_button_posts_to_chat_start(self):
        from unittest import mock
        from django.core.cache import cache
        cache.clear()
        a = User.objects.create_user('a1@x.com', 'pw12345678', name='A', role='generator')
        b = User.objects.create_user('b1@x.com', 'pw12345678', name='B', role='collector')
        self.client.force_login(a)
        # chat is only offered between people who have a working relation; pretend they have one
        with mock.patch('apps.chat.relations.can_chat', return_value=True), mock.patch('apps.chat.views.can_chat', return_value=True):
            html = self.client.get(f'/social/u/{b.pk}/').content.decode()
            self.assertIn('<form method="post" action="/chat/start/', html)  # a form, not a plain link
            self.assertNotIn('<a class="btn btn-ghost" href="/chat/start/', html)
            self.assertEqual(self.client.post(f'/chat/start/{b.pk}/').status_code, 302)
        self.assertEqual(self.client.get(f'/chat/start/{b.pk}/').status_code, 405)  # a plain link can never work
