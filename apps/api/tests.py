"""Mobile API: sign-in, tokens, role rules, and the same privacy rules as the website."""

import io
from django.contrib.auth import get_user_model
from django.test import Client
from PIL import Image
from apps.chat.relations import get_conversation
from apps.core.tests import Base
from apps.marketplace.models import Listing, Order
from apps.logistics.models import Pickup
from .models import ApiToken

API = '/api/v1/'
U = get_user_model()


class ApiBase(Base):
    def call(self, token, method, path, body=None, **extra):
        c = Client()
        h = {'HTTP_AUTHORIZATION': f'Bearer {token}'} if token else {}
        fn = getattr(c, method)
        if method in ('post', 'patch', 'put') and not extra.get('content_type'):
            extra['content_type'] = 'application/json'
        if method in ('post', 'patch') and extra.get('content_type') == 'application/json':
            import json

            body = json.dumps(body or {})
        return fn(API + path, body, **h, **extra) if body is not None else fn(API + path, **h)

    def token(self, user, pw='demo1234'):
        r = Client().post(
            API + 'auth/login/',
            {'ident': user.email, 'password': pw},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()['token']


class AuthApiTests(ApiBase):
    def test_login_returns_token_and_user(self):
        r = Client().post(
            API + 'auth/login/',
            {'ident': 'amina@circularai.app', 'password': 'demo1234'},
            content_type='application/json',
        )
        j = r.json()
        self.assertEqual(j['user']['role'], 'generator')
        self.assertNotIn('password', j['user'])
        self.assertEqual(ApiToken.objects.count(), 1)

    def test_token_is_stored_hashed(self):
        t = self.token(self.gen)
        self.assertFalse(ApiToken.objects.filter(key_hash=t).exists())

    def test_phone_login(self):
        r = Client().post(
            API + 'auth/login/',
            {'ident': '0700 000 001', 'password': 'demo1234'},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 200)

    def test_wrong_password_and_lockout(self):
        for _ in range(5):
            r = Client().post(
                API + 'auth/login/',
                {'ident': 'amina@circularai.app', 'password': 'bad'},
                content_type='application/json',
            )
            self.assertEqual(r.status_code, 401)
        r = Client().post(
            API + 'auth/login/',
            {'ident': 'amina@circularai.app', 'password': 'demo1234'},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 429)

    def test_staff_cannot_use_app_login(self):
        r = Client().post(
            API + 'auth/login/',
            {'ident': 'admin@circularai.app', 'password': 'demo1234'},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(ApiToken.objects.count(), 0)

    def test_requests_need_a_token(self):
        for path in ('me/', 'orders/', 'wallet/', 'chat/', 'pickups/', 'dashboard/'):
            self.assertEqual(self.call(None, 'get', path).status_code, 401, path)
        self.assertEqual(self.call('nonsense', 'get', 'me/').status_code, 401)

    def test_session_cookie_does_not_authenticate_api(self):
        c = self.login(self.gen)
        self.assertEqual(c.get(API + 'me/').status_code, 401)

    def test_logout_revokes_and_expiry(self):
        t = self.token(self.gen)
        self.assertEqual(self.call(t, 'get', 'me/').status_code, 200)
        self.call(t, 'post', 'auth/logout/')
        self.assertEqual(self.call(t, 'get', 'me/').status_code, 401)
        t2 = self.token(self.gen)
        from django.utils import timezone

        ApiToken.objects.update(expires=timezone.now() - timezone.timedelta(days=1))
        self.assertEqual(self.call(t2, 'get', 'me/').status_code, 401)

    def test_signup_and_cannot_pick_staff_role(self):
        body = {
            'name': 'New Person',
            'email': 'new@example.com',
            'phone': '0711222333',
            'role': 'collector',
            'area': 'Kutus',
            'password': 'S3cure-pass-77',
            'confirm': 'S3cure-pass-77',
            'terms': True,
        }
        r = Client().post(API + 'auth/signup/', body, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['user']['role'], 'collector')
        r = Client().post(
            API + 'auth/signup/',
            {**body, 'email': 'x@example.com', 'phone': '0711222334', 'role': 'admin'},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 400)

    def test_profile_update_and_password_change(self):
        t = self.token(self.gen)
        r = self.call(t, 'patch', 'me/', {'name': 'Amina K', 'area': 'Kutus'})
        self.assertEqual(r.json()['user']['name'], 'Amina K')
        self.assertEqual(self.call(t, 'patch', 'me/', {'area': 'Mars'}).status_code, 400)
        bad = self.call(t, 'post', 'auth/password/', {'current': 'nope', 'new': 'Another-pass-99'})
        self.assertEqual(bad.status_code, 403)
        ok = self.call(
            t, 'post', 'auth/password/', {'current': 'demo1234', 'new': 'Another-pass-99'}
        )
        self.assertEqual(ok.status_code, 200)


class MarketApiTests(ApiBase):
    def test_listings_public_pins_are_rounded_owner_sees_exact(self):
        l = Listing.objects.filter(status='open').first()
        l.lat, l.lon = -0.123456, 37.654321
        l.save()
        pub = Client().get(API + f'listings/{l.pk}/').json()['listing']
        self.assertEqual((pub['lat'], pub['lon']), (-0.12, 37.65))
        t = self.token(l.owner)
        own = self.call(t, 'get', f'listings/{l.pk}/').json()['listing']
        self.assertEqual((own['lat'], own['lon']), (-0.123456, 37.654321))
        self.assertNotIn('email', pub['owner'])
        self.assertNotIn('phone', pub['owner'])

    def test_listing_filters_and_paging(self):
        r = Client().get(API + 'listings/?sort=value&page=1').json()
        self.assertIn('items', r)
        vals = [i['value'] for i in r['items']]
        self.assertEqual(vals, sorted(vals, reverse=True))

    def test_create_listing_only_for_generators(self):
        from apps.marketplace.models import Material

        m = Material.objects.first()
        body = {'material': m.pk, 'kg': '12', 'quality': '0.8', 'area': 'Kutus', 'note': 'x'}
        tg = self.token(self.gen)
        r = Client().post(API + 'listings/new/', body, HTTP_AUTHORIZATION=f'Bearer {tg}')
        self.assertEqual(r.status_code, 201, r.content)
        tb = self.token(self.buy)
        r = Client().post(API + 'listings/new/', body, HTTP_AUTHORIZATION=f'Bearer {tb}')
        self.assertEqual(r.status_code, 403)
        bad = Client().post(
            API + 'listings/new/', {**body, 'kg': '-4'}, HTTP_AUTHORIZATION=f'Bearer {tg}'
        )
        self.assertEqual(bad.status_code, 400)

    def test_buy_flow_and_isolation(self):
        l = (
            Listing.objects.filter(status='open', orders__isnull=True)
            .exclude(owner=self.buy)
            .first()
        )
        tb = self.token(self.buy)
        r = self.call(tb, 'post', f'listings/{l.pk}/buy/')
        self.assertEqual(r.status_code, 201, r.content)
        oid = r.json()['order']['id']
        again = self.call(self.token(self.buy), 'post', f'listings/{l.pk}/buy/')
        self.assertEqual(again.status_code, 404)  # no longer open
        self.assertEqual(self.call(tb, 'get', f'orders/{oid}/').status_code, 200)
        # an unrelated customer cannot read this order
        from django.contrib.auth import get_user_model

        other = get_user_model().objects.filter(role='generator').exclude(pk=l.owner_id).first()
        stranger = self.token(other)
        self.assertEqual(self.call(stranger, 'get', f'orders/{oid}/').status_code, 404)
        self.assertEqual(self.call(stranger, 'post', f'orders/{oid}/pay/', {}).status_code, 403)
        # generators cannot buy
        tg = self.token(self.gen)
        l2 = Listing.objects.filter(status='open').exclude(owner=self.gen).first()
        self.assertEqual(self.call(tg, 'post', f'listings/{l2.pk}/buy/').status_code, 403)

    def test_pay_needs_verified_email_and_mpesa(self):
        l = (
            Listing.objects.filter(status='open', orders__isnull=True)
            .exclude(owner=self.buy)
            .first()
        )
        tb = self.token(self.buy)
        oid = self.call(tb, 'post', f'listings/{l.pk}/buy/').json()['order']['id']
        self.buy.email_verified = False
        self.buy.save()
        r = self.call(tb, 'post', f'orders/{oid}/pay/', {'phone': '0712345678'})
        self.assertEqual(r.status_code, 403)
        self.buy.email_verified = True
        self.buy.save()
        r = self.call(tb, 'post', f'orders/{oid}/pay/', {'phone': '12'})
        self.assertEqual(r.status_code, 400)

    def test_scan_requires_image_and_returns_estimate(self):
        t = self.token(self.gen)
        self.assertEqual(
            Client().post(API + 'scan/', HTTP_AUTHORIZATION=f'Bearer {t}').status_code, 400
        )
        buf = io.BytesIO()
        Image.new('RGB', (200, 200), (120, 160, 90)).save(buf, 'JPEG')
        buf.seek(0)
        buf.name = 'a.jpg'
        r = Client().post(
            API + 'scan/', {'image': buf, 'kg': '3'}, HTTP_AUTHORIZATION=f'Bearer {t}'
        )
        self.assertEqual(r.status_code, 200, r.content)
        j = r.json()
        self.assertIn('label', j)
        self.assertIn('estimate', j)
        self.assertTrue(j['classes'])
        fb = self.call(t, 'post', f"scan/{j['scan_id']}/feedback/", {'label': j['classes'][0]})
        self.assertEqual(fb.status_code, 200)
        other = self.token(self.gen2)
        self.assertEqual(
            self.call(
                other, 'post', f"scan/{j['scan_id']}/feedback/", {'label': j['classes'][0]}
            ).status_code,
            404,
        )


class OpsApiTests(ApiBase):
    def test_chat_membership_and_features(self):
        l = Listing.objects.filter(owner=self.gen, status='open', orders__isnull=True).first()
        Order.objects.create(listing=l, buyer=self.buy, amount=100)
        conv = get_conversation(self.gen, self.buy)
        tg, ts = self.token(self.gen), self.token(self.buy)
        r = self.call(tg, 'post', f'chat/{conv.pk}/send/', {'body': 'Hello'})
        self.assertEqual(r.status_code, 201)
        mid = r.json()['id']
        reply = self.call(
            ts, 'post', f'chat/{conv.pk}/send/', {'body': 'Hi', 'reply_to': mid}
        ).json()
        self.assertEqual(reply['reply']['body'], 'Hello')
        poll = self.call(tg, 'get', f'chat/{conv.pk}/messages/?after={mid}').json()
        self.assertEqual([m['body'] for m in poll['messages']], ['Hi'])
        self.assertEqual(
            self.call(ts, 'post', f'chat/message/{mid}/react/', {'emoji': '👍'}).status_code, 200
        )
        self.assertEqual(self.call(ts, 'post', f'chat/message/{mid}/delete/').status_code, 404)
        self.assertEqual(self.call(tg, 'post', f'chat/message/{mid}/delete/').status_code, 200)
        # outsider
        out = self.token(self.gen2)
        self.assertEqual(self.call(out, 'get', f'chat/{conv.pk}/messages/').status_code, 404)
        self.assertEqual(
            self.call(out, 'post', f'chat/{conv.pk}/send/', {'body': 'x'}).status_code, 404
        )
        inbox = self.call(tg, 'get', 'chat/').json()
        self.assertTrue(inbox['items'])
        for p in inbox['people'] + [i['peer'] for i in inbox['items']]:
            self.assertNotIn('email', p)

    def test_cannot_start_chat_with_unrelated_user(self):
        t = self.token(self.gen2)
        stranger = self.col
        # gen2 may reach support/admin only through relations; a random collector is not allowed
        from apps.chat.relations import can_chat

        if not can_chat(self.gen2, stranger):
            self.assertEqual(self.call(t, 'post', f'chat/start/{stranger.pk}/').status_code, 404)

    def test_pickup_flow(self):
        tg = self.token(self.gen)
        l = Listing.objects.filter(owner=self.gen, status='open').first()
        r = self.call(tg, 'post', f'listings/{l.pk}/pickup/', {'window': 'Morning'})
        self.assertIn(r.status_code, (200, 201))
        p = Pickup.objects.filter(listing=l).first()
        if p.status == 'requested':
            self.call(self.token(self.col), 'post', f'pickups/{p.pk}/accept/')
            p.refresh_from_db()
        self.assertEqual(p.status, 'scheduled')
        tc = self.token(p.collector)
        # a generator cannot advance a pickup
        self.assertEqual(self.call(tg, 'post', f'pickups/{p.pk}/advance/').status_code, 403)
        self.assertEqual(self.call(tc, 'post', f'pickups/{p.pk}/advance/').status_code, 200)
        self.assertEqual(self.call(tc, 'get', 'routes/').status_code, 200)
        self.assertEqual(
            self.call(
                tc, 'patch', 'collector/settings/', {'on_duty': False, 'radius_km': 10}
            ).status_code,
            200,
        )
        self.assertEqual(self.call(tg, 'get', 'routes/').status_code, 403)

    def test_wallet_dashboard_notifications_export(self):
        t = self.token(self.gen)
        self.assertIn('balance', self.call(t, 'get', 'wallet/').json())
        self.assertIn('unread_messages', self.call(t, 'get', 'dashboard/').json())
        self.assertEqual(self.call(t, 'get', 'notifications/').status_code, 200)
        self.assertEqual(self.call(t, 'post', 'notifications/read/').status_code, 200)
        self.assertEqual(self.call(t, 'get', 'me/export/').status_code, 200)

    def test_delete_account_needs_password_and_revokes_tokens(self):
        t = self.token(self.gen2)
        self.assertEqual(self.call(t, 'post', 'me/delete/', {'password': 'nope'}).status_code, 403)
        r = self.call(t, 'post', 'me/delete/', {'password': 'demo1234'})
        self.assertIn(r.status_code, (200, 409))
        if r.status_code == 200:
            self.assertEqual(self.call(t, 'get', 'me/').status_code, 401)

    def test_tickets(self):
        t = self.token(self.gen)
        self.assertEqual(self.call(t, 'post', 'tickets/', {'subject': 'hi'}).status_code, 400)
        r = self.call(t, 'post', 'tickets/', {'subject': 'My pickup is late'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(self.call(t, 'get', 'tickets/').json()['items']), 1)


class StaffTokenTests(ApiBase):
    def test_staff_token_is_refused_on_member_endpoints(self):
        key = ApiToken.issue(self.adm)
        for path in ('orders/', 'wallet/', 'listings/mine/', 'dashboard/', 'pickups/'):
            self.assertEqual(self.call(key, 'get', path).status_code, 401, path)


class ExtraApiTests(ApiBase):
    def _delivered_pickup(self):
        l = Listing.objects.filter(owner=self.gen, status='open').first()
        p = Pickup.objects.create(
            listing=l, generator=self.gen, collector=self.col, status='delivered'
        )
        return p

    def test_device_token_register_and_remove(self):
        t = self.token(self.gen)
        tok = 'x' * 40
        self.assertEqual(
            self.call(t, 'post', 'devices/', {'token': tok, 'platform': 'android'}).status_code, 200
        )
        from .models import DeviceToken

        self.assertEqual(DeviceToken.objects.filter(user=self.gen).count(), 1)
        # the same phone signing in as someone else moves the token, never duplicates it
        t2 = self.token(self.gen2)
        self.call(t2, 'post', 'devices/', {'token': tok})
        self.assertEqual(DeviceToken.objects.count(), 1)
        self.assertEqual(DeviceToken.objects.get().user, self.gen2)
        self.assertEqual(self.call(t, 'post', 'devices/', {'token': 'short'}).status_code, 400)
        self.call(t2, 'post', 'devices/', {'token': tok, 'remove': True})
        self.assertEqual(DeviceToken.objects.count(), 0)

    def test_review_rules(self):
        p = self._delivered_pickup()
        tg, tc = self.token(self.gen), self.token(self.col)
        self.assertEqual(
            self.call(tg, 'post', f'reviews/pickup/{p.pk}/', {'stars': 9}).status_code, 400
        )
        ok = self.call(tg, 'post', f'reviews/pickup/{p.pk}/', {'stars': 5, 'comment': 'Great'})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()['mine']['stars'], 5)
        self.assertEqual(
            self.call(tg, 'post', f'reviews/pickup/{p.pk}/', {'stars': 1}).status_code, 409
        )
        self.assertEqual(self.call(tc, 'get', f'reviews/pickup/{p.pk}/').json()['mine'], None)
        stranger = self.token(self.gen2)
        self.assertEqual(self.call(stranger, 'get', f'reviews/pickup/{p.pk}/').status_code, 403)

    def test_dispute_rules(self):
        p = self._delivered_pickup()
        tg = self.token(self.gen)
        self.assertEqual(
            self.call(tg, 'post', f'disputes/pickup/{p.pk}/', {'reason': 'late'}).status_code, 400
        )
        self.assertEqual(
            self.call(
                tg, 'post', f'disputes/pickup/{p.pk}/', {'reason': 'The collector never arrived'}
            ).status_code,
            201,
        )
        stranger = self.token(self.gen2)
        self.assertEqual(
            self.call(
                stranger,
                'post',
                f'disputes/pickup/{p.pk}/',
                {'reason': 'I want to complain about this'},
            ).status_code,
            404,
        )

    def test_tracking_only_for_the_two_parties(self):
        p = self._delivered_pickup()
        self.assertEqual(
            self.call(self.token(self.gen), 'get', f'pickups/{p.pk}/where/').status_code, 200
        )
        self.assertEqual(
            self.call(self.token(self.col), 'get', f'pickups/{p.pk}/where/').status_code, 200
        )
        self.assertEqual(
            self.call(self.token(self.gen2), 'get', f'pickups/{p.pk}/where/').status_code, 404
        )

    def test_firm_register_and_product(self):
        from apps.marketplace.models import Material

        tf = self.token(U.objects.get(email='ecoplast@circularai.app'))
        m = Material.objects.exclude(slug='general').first()
        r = self.call(
            tf,
            'post',
            'firm/',
            {
                'name': 'EcoPlast',
                'area': 'Kutus',
                'radius_km': 40,
                'about': 'x',
                'materials': [m.pk],
                'lat': -0.56,
                'lon': 37.28,
            },
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['firm']['name'], 'EcoPlast')
        bad = self.call(
            tf,
            'post',
            'firm/',
            {'name': 'E', 'area': 'Kutus', 'radius_km': 40, 'lat': 10, 'lon': 10},
        )
        self.assertEqual(bad.status_code, 400)
        r = Client().post(
            API + 'firm/products/new/',
            {'name': 'Bench', 'price': 1500, 'stock': 3, 'weight_kg': 4, 'active': 'on'},
            HTTP_AUTHORIZATION=f'Bearer {tf}',
        )
        self.assertEqual(r.status_code, 201, r.content)
        # other roles cannot manage firms
        self.assertEqual(self.call(self.token(self.gen), 'get', 'firm/').status_code, 403)
        # unverified firms are not public
        from apps.firms.models import Firm

        Firm.objects.filter(name='EcoPlast').update(verified=False)
        names = [f['name'] for f in Client().get(API + 'firms/').json()['items']]
        self.assertNotIn('EcoPlast', names)
        self.assertEqual(Client().get(API + 'firms/1/').status_code, 404)

    def test_impact_public_and_certificate_private(self):
        self.assertEqual(Client().get(API + 'impact/').status_code, 200)
        self.assertEqual(self.call(None, 'get', 'certificate/').status_code, 401)
        j = self.call(self.token(self.gen), 'get', 'certificate/').json()
        self.assertTrue(j['path'].startswith('/certificate/'))
        self.assertEqual(Client().get(j['path']).status_code, 200)

    def test_survey_scores_and_help(self):
        t = self.token(self.gen)
        body = {f'q{i}': (5 if i % 2 else 1) for i in range(1, 11)}
        self.assertEqual(self.call(t, 'post', 'survey/', body).status_code, 201)
        from apps.core.models import SurveyResponse

        self.assertEqual(SurveyResponse.objects.get().score, 100.0)
        self.assertEqual(self.call(t, 'post', 'survey/', {'q1': 3}).status_code, 400)
        self.assertTrue(Client().get(API + 'help/').json()['sections'])


class StorageAndPushTests(ApiBase):
    def test_default_storage_is_still_local_when_supabase_unset(self):
        from django.core.files.storage import default_storage

        self.assertEqual(type(default_storage._wrapped).__name__, 'FileSystemStorage')

    def test_supabase_storage_uploads_with_random_name_and_public_url(self):
        from unittest import mock
        from django.core.files.base import ContentFile
        from django.test import override_settings
        from apps.core.storage import SupabaseStorage

        with override_settings(
            SUPABASE_URL='https://x.supabase.co', SUPABASE_SERVICE_KEY='k', SUPABASE_BUCKET='photos'
        ):
            st = SupabaseStorage()
            with mock.patch('apps.core.storage.requests.post') as post:
                post.return_value.status_code = 200
                name = st.save('listings/mine.jpg', ContentFile(b'abc'))
            self.assertTrue(name.startswith('listings/') and name.endswith('.jpg'))
            self.assertNotIn('mine', name)
            self.assertEqual(post.call_args.kwargs['headers']['Authorization'], 'Bearer k')
            self.assertEqual(
                st.url(name), f'https://x.supabase.co/storage/v1/object/public/photos/{name}'
            )
            with mock.patch('apps.core.storage.requests.post') as post:
                post.return_value.status_code = 403
                post.return_value.text = 'denied'
                with self.assertRaises(OSError):
                    st.save('a.jpg', ContentFile(b'x'))

    def test_fcm_does_nothing_without_credentials_and_sends_with_them(self):
        import json
        from unittest import mock
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from django.test import override_settings
        from . import fcm
        from .models import DeviceToken

        DeviceToken.objects.create(user=self.gen, token='t' * 40)
        self.assertEqual(fcm.send(self.gen, 'Hi', 'there'), 0)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()
        acc = json.dumps(
            {
                'client_email': 'a@b.iam.gserviceaccount.com',
                'private_key': pem,
                'project_id': 'demo',
            }
        )
        with (
            override_settings(FCM_SERVICE_ACCOUNT=acc),
            mock.patch('apps.api.fcm.requests.post') as post,
        ):
            post.return_value.status_code = 200
            post.return_value.json.return_value = {'access_token': 'tok'}
            self.assertEqual(fcm.send(self.gen, 'Hi', 'there', '/orders/'), 1)
            sent = post.call_args_list[-1]
            self.assertIn('/projects/demo/messages:send', sent.args[0])
            self.assertEqual(sent.kwargs['json']['message']['data']['url'], '/orders/')
        # a dead token is removed
        with (
            override_settings(FCM_SERVICE_ACCOUNT=acc),
            mock.patch('apps.api.fcm.requests.post') as post,
        ):
            post.return_value.status_code = 404
            post.return_value.text = 'UNREGISTERED'
            post.return_value.json.return_value = {'access_token': 'tok2'}
            from django.core.cache import cache

            cache.clear()
            fcm.send(self.gen, 'Hi')
        self.assertEqual(DeviceToken.objects.count(), 0)


class StaffApiTests(ApiBase):
    def _signin(self, user, pw='demo1234'):
        """Password step, then read the code from the email, then verify. Returns the staff token."""
        from django.core import mail

        mail.outbox.clear()
        r = Client().post(
            API + 'staff/auth/login/',
            {'ident': user.email, 'password': pw},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        challenge = r.json()['challenge']
        code = mail.outbox[-1].body.split('Your code: ')[1][:6]
        r = Client().post(
            API + 'staff/auth/verify/',
            {'challenge': challenge, 'code': code},
            content_type='application/json',
        )
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()['token']

    def test_signin_needs_the_emailed_code(self):
        t = self._signin(self.adm)
        self.assertEqual(self.call(t, 'get', 'staff/portal/').status_code, 200)

    def test_wrong_code_is_refused_and_runs_out(self):
        r = Client().post(
            API + 'staff/auth/login/',
            {'ident': self.adm.email, 'password': 'demo1234'},
            content_type='application/json',
        )
        c = r.json()['challenge']
        for i in range(3):
            r = Client().post(
                API + 'staff/auth/verify/',
                {'challenge': c, 'code': '000000'},
                content_type='application/json',
            )
            self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json().get('code'), 'expired')
        self.assertEqual(ApiToken.objects.count(), 0)

    def test_member_and_wrong_password_get_the_same_answer(self):
        a = Client().post(
            API + 'staff/auth/login/',
            {'ident': self.gen.email, 'password': 'demo1234'},
            content_type='application/json',
        )
        b = Client().post(
            API + 'staff/auth/login/',
            {'ident': self.adm.email, 'password': 'nope'},
            content_type='application/json',
        )
        self.assertEqual(a.status_code, 401)
        self.assertEqual(a.json(), b.json())

    def test_staff_token_expires_in_hours_and_member_token_is_refused(self):
        t = self._signin(self.sup)
        tok = ApiToken.objects.get(user=self.sup)
        hours = (tok.expires - tok.created).total_seconds() / 3600
        self.assertLess(hours, 13)
        member = self.token(self.gen)
        for path in ('staff/portal/', 'staff/overview/', 'staff/hr/people/'):
            self.assertEqual(self.call(member, 'get', path).status_code, 401, path)

    def test_roles_are_enforced(self):
        sup = self._signin(self.sup)
        self.assertEqual(self.call(sup, 'get', 'staff/overview/').status_code, 403)
        self.assertEqual(self.call(sup, 'get', 'staff/hr/people/').status_code, 403)
        self.assertEqual(self.call(sup, 'get', 'staff/payments/').status_code, 403)
        self.assertEqual(self.call(sup, 'get', 'staff/tickets/').status_code, 200)
        self.assertEqual(self.call(sup, 'get', 'staff/disputes/').status_code, 200)

    def test_clock_in_and_out_once_a_day(self):
        t = self._signin(self.sup)
        a = self.call(t, 'post', 'staff/clock/').json()
        self.assertIsNone(a['today']['clock_out'])
        b = self.call(t, 'post', 'staff/clock/').json()
        self.assertIsNotNone(b['today']['clock_out'])
        c = self.call(t, 'post', 'staff/clock/').json()
        self.assertIn('already', c['message'])
        self.assertEqual(
            self.call(t, 'get', 'staff/portal/').json()['today']['day'], a['today']['day']
        )

    def test_payroll_flow_and_separation_of_duties(self):
        from apps.staff.models import Payslip

        t = self._signin(self.adm)
        self.call(t, 'get', 'staff/hr/people/')  # makes sure every staff member has a profile
        self.assertEqual(self.call(t, 'post', 'staff/hr/payroll/', {}).status_code, 200)
        slip = Payslip.objects.filter(user=self.sup).first()
        self.assertEqual(slip.status, 'draft')
        r = self.call(t, 'patch', f'staff/hr/payslips/{slip.pk}/', {'allowances': 500})
        self.assertEqual(r.json()['payslip']['allowances'], 500)
        # a draft is not visible to its owner
        st = self._signin(self.sup)
        self.assertEqual(self.call(st, 'get', f'staff/payslips/{slip.pk}/').status_code, 404)
        self.call(t, 'post', f'staff/hr/payslips/{slip.pk}/', {'action': 'approve'})
        self.assertEqual(self.call(st, 'get', f'staff/payslips/{slip.pk}/').status_code, 200)
        bad = self.call(
            t, 'post', f'staff/hr/payslips/{slip.pk}/', {'action': 'pay', 'reference': 'x'}
        )
        self.assertEqual(bad.status_code, 400)
        ok = self.call(
            t, 'post', f'staff/hr/payslips/{slip.pk}/', {'action': 'pay', 'reference': 'QWE123456'}
        )
        self.assertEqual(ok.json()['payslip']['status'], 'paid')
        # approved/paid slips are locked
        self.assertEqual(
            self.call(t, 'patch', f'staff/hr/payslips/{slip.pk}/', {'basic': 1}).status_code, 400
        )

    def test_admin_cannot_approve_own_payslip(self):
        from apps.staff.models import Payslip

        t = self._signin(self.adm)
        self.call(t, 'get', 'staff/hr/people/')
        self.call(t, 'post', 'staff/hr/payroll/', {})
        own = Payslip.objects.get(user=self.adm)
        r = self.call(t, 'post', f'staff/hr/payslips/{own.pk}/', {'action': 'approve'})
        self.assertEqual(r.status_code, 403)

    def test_admin_users_and_audit(self):
        t = self._signin(self.adm)
        users = self.call(t, 'get', 'staff/users/?q=amina').json()['items']
        self.assertEqual(len(users), 1)
        r = self.call(t, 'patch', f"staff/users/{self.gen.pk}/", {'active': False})
        self.assertFalse(r.json()['user']['active'])
        self.assertFalse(U.objects.get(pk=self.gen.pk).is_active)
        self.assertEqual(
            self.call(t, 'patch', f'staff/users/{self.adm.pk}/', {'active': False}).status_code, 403
        )
        log = self.call(t, 'get', 'staff/audit/').json()
        self.assertTrue(log['intact'])
        self.assertTrue(any(a['action'] == 'admin.suspended' for a in log['items']))

    def test_hr_can_hire_but_not_make_an_admin(self):
        from apps.staff.models import StaffProfile

        hr = U.objects.create_user(
            'hr@circularai.app', 'demo1234', name='Hana HR', role='hr', email_verified=True
        )
        t = self._signin(hr)
        r = self.call(
            t,
            'post',
            'staff/hr/people/',
            {'name': 'New Analyst', 'email': 'new@x.co', 'role': 'admin'},
        )
        self.assertEqual(r.status_code, 403)
        r = self.call(
            t,
            'post',
            'staff/hr/people/',
            {
                'name': 'New Analyst',
                'email': 'new@x.co',
                'role': 'analyst',
                'monthly_salary': 50000,
            },
        )
        self.assertEqual(r.status_code, 201)
        self.assertTrue(StaffProfile.objects.filter(user__email='new@x.co').exists())
        admin_profile = StaffProfile.objects.get_or_create(user=self.adm)[0]
        self.assertEqual(
            self.call(
                t, 'patch', f'staff/hr/people/{admin_profile.pk}/', {'monthly_salary': 1}
            ).status_code,
            403,
        )

    def test_analyst_tools_and_staff_chat(self):
        an = U.objects.create_user(
            'an@circularai.app', 'demo1234', name='Ann Analyst', role='analyst', email_verified=True
        )
        t = self._signin(an)
        for path in (
            'staff/analytics/',
            'staff/warehouse/',
            'staff/mining/',
            'staff/surveys/',
            'staff/model-eval/',
        ):
            self.assertEqual(self.call(t, 'get', path).status_code, 200, path)
        self.assertEqual(self.call(t, 'get', 'staff/users/').status_code, 403)
        self.assertEqual(self.call(t, 'get', 'chat/').status_code, 200)

    def test_changing_role_signs_the_user_out(self):
        t = self._signin(self.adm)
        mt = self.token(self.gen)
        self.call(t, 'patch', f'staff/users/{self.gen.pk}/', {'role': 'buyer'})
        self.assertEqual(ApiToken.objects.filter(user=self.gen).count(), 0)
        self.assertEqual(self.call(mt, 'get', 'wallet/').status_code, 401)

    def test_every_admin_endpoint_answers(self):
        t = self._signin(self.adm)
        paths = (
            'staff/overview/ staff/users/ staff/audit/ staff/errors/ staff/health/ staff/system/ '
            'staff/payments/ staff/firms/ staff/dispatch/ staff/models/ staff/model-eval/ '
            'staff/analytics/ staff/warehouse/ staff/mining/ staff/surveys/ staff/tickets/ '
            'staff/disputes/ staff/hr/people/ staff/hr/attendance/ staff/hr/payroll/ '
            'staff/hr/jobs/ staff/hr/applications/ staff/portal/ staff/payslips/'
        ).split()
        for p in paths:
            r = self.call(t, 'get', p)
            self.assertEqual(r.status_code, 200, f'{p}: {r.content[:200]}')
        self.assertEqual(
            self.call(t, 'post', 'staff/dispatch/', {'action': 'auto'}).status_code, 200
        )
        self.assertEqual(self.call(t, 'post', 'staff/warehouse/', {}).status_code, 200)
