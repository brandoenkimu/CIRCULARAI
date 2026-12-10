import io
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from apps.accounts.models import User
from .models import Block, Post, SocialProfile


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
        self.post(self.staff)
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
