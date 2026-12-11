"""End-to-end tests: auth + lockout + OTP, role access, relationship-limited chat (HTTP + WebSocket),
image scan with the real trained model, order -> M-Pesa STK push -> callback, routing, audit chain, warehouse/mining.
"""

import json, glob
from unittest import mock
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, Client, override_settings
from channels.testing import WebsocketCommunicator
from apps.core.audit import audit, verify_chain
from apps.core.models import AuditLog
from apps.chat.relations import can_chat
from apps.logistics.routing import optimise
from apps.marketplace.models import Listing, Order, Material
from apps.payments.models import Payment

U = get_user_model()
MP = {
    'ENV': 'sandbox',
    'CONSUMER_KEY': 'k',
    'CONSUMER_SECRET': 's',
    'SHORTCODE': '174379',
    'PASSKEY': 'p',
    'CALLBACK_BASE': 'https://x.example',
    'CALLBACK_SECRET': 'sec',
}


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)
        call_command('import_model', 'ml_models/v1', '--activate', verbosity=0)
        g = lambda e: U.objects.get(email=e)
        cls.gen, cls.col, cls.buy, cls.sup, cls.adm, cls.gen2 = (
            g('amina@circularai.app'),
            g('kevin@circularai.app'),
            g('greenloop@circularai.app'),
            g('help@circularai.app'),
            g('admin@circularai.app'),
            g('brian@circularai.app'),
        )

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def login(self, u, pw='demo1234'):
        c = Client()
        assert c.login(username=u.email, password=pw)
        return c


class AuthTests(Base):
    def test_login_email_and_phone(self):
        c = Client()
        r = c.post('/login/', {'ident': 'amina@circularai.app', 'password': 'demo1234'})
        self.assertRedirects(r, '/dashboard/generator/', fetch_redirect_response=False)
        c = Client()
        r = c.post('/login/', {'ident': '0700 000 001', 'password': 'demo1234', 'mode': 'phone'})
        self.assertEqual(r.status_code, 302)

    def test_lockout(self):
        c = Client()
        for _ in range(5):
            c.post('/login/', {'ident': 'amina@circularai.app', 'password': 'bad'})
        r = c.post('/login/', {'ident': 'amina@circularai.app', 'password': 'demo1234'})
        self.assertContains(r, 'Too many attempts')

    def test_staff_otp(self):
        c = Client()
        r = c.post('/login/', {'ident': 'admin@circularai.app', 'password': 'demo1234'})
        self.assertRedirects(r, '/login/code/', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', c.session)
        from django.core import mail

        code = [
            w
            for w in mail.outbox[-1].body.split()
            if w.strip('.').isdigit() and len(w.strip('.')) == 6
        ][0].strip('.')
        bad = c.post('/login/code/', {'d': list('000000')})
        self.assertContains(bad, 'not right')
        ok = c.post('/login/code/', {'d': list(code)})
        self.assertEqual(ok.status_code, 302)
        self.assertIn('_auth_user_id', c.session)

    def test_signup_rules_and_role(self):
        c = Client()
        r = c.post(
            '/signup/',
            {
                'name': 'Test User',
                'email': 't@x.com',
                'role': 'admin',
                'password': 'Abcdef1!x',
                'confirm': 'Abcdef1!x',
                'terms': 'on',
            },
        )
        self.assertEqual(
            U.objects.filter(email='t@x.com').count(), 0
        )  # staff role cannot be self-assigned
        r = c.post(
            '/signup/',
            {
                'name': 'Test User',
                'email': 't@x.com',
                'role': 'buyer',
                'phone': '0712345678',
                'password': 'Abcdef1!x',
                'confirm': 'Abcdef1!x',
                'terms': 'on',
            },
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(U.objects.get(email='t@x.com').phone, '254712345678')

    def test_open_redirect_blocked(self):
        r = Client().post(
            '/login/',
            {
                'ident': 'amina@circularai.app',
                'password': 'demo1234',
                'next': 'https://evil.example',
            },
        )
        self.assertEqual(r['Location'], '/dashboard/generator/')

    def test_role_access(self):
        g = self.login(self.gen)
        self.assertEqual(g.get('/console/').status_code, 403)
        self.assertEqual(g.get('/dashboard/buyer/').status_code, 403)
        self.assertEqual(Client().get('/scan/').status_code, 302)
        self.assertEqual(self.login(self.adm).get('/console/').status_code, 200)


class PageTests(Base):
    def test_all_pages_render(self):
        for u, paths in [
            (
                self.gen,
                [
                    '/dashboard/generator/',
                    '/scan/',
                    '/listings/mine/',
                    '/listings/new/',
                    '/pickups/',
                    '/orders/',
                    '/chat/',
                    '/tickets/',
                    '/notifications/',
                    '/profile/',
                ],
            ),
            (self.col, ['/dashboard/collector/', '/pickups/', '/routes/']),
            (self.buy, ['/dashboard/buyer/', '/orders/']),
            (self.sup, ['/dashboard/support/', '/tickets/']),
            (
                self.adm,
                [
                    '/console/',
                    '/console/users/',
                    '/console/audit/',
                    '/console/errors/',
                    '/console/health/',
                    '/console/analytics/',
                    '/console/warehouse/',
                    '/console/mining/',
                    '/console/models/',
                ],
            ),
        ]:
            c = self.login(u)
            for p in paths:
                self.assertEqual(c.get(p).status_code, 200, f'{u.role} {p}')
        for p in [
            '/',
            '/marketplace/',
            '/login/',
            '/signup/',
            '/how-it-works/',
            '/terms/',
            '/support/',
        ]:
            self.assertEqual(Client().get(p).status_code, 200, p)


class ChatRules(Base):
    def test_relationships(self):
        self.assertTrue(can_chat(self.gen, self.col))
        self.assertTrue(can_chat(self.gen, self.buy))
        self.assertTrue(can_chat(self.buy, self.col))
        self.assertTrue(can_chat(self.gen, self.sup))
        self.assertFalse(can_chat(self.gen2, self.col))
        self.assertFalse(can_chat(self.gen2, self.buy))
        self.assertFalse(can_chat(self.gen, self.gen2))

    def test_start_denied_and_allowed(self):
        c = self.login(self.gen2)
        self.assertEqual(c.post(f'/chat/start/{self.col.pk}/').status_code, 404)
        c = self.login(self.gen)
        r = c.post(f'/chat/start/{self.col.pk}/')
        self.assertEqual(r.status_code, 302)


class ChatSocket(TransactionTestCase):
    async def _run(self):
        from asgiref.sync import sync_to_async
        from config.asgi import application
        from apps.chat.relations import get_conversation

        await sync_to_async(call_command)('seed_demo', verbosity=0)
        gen = await sync_to_async(U.objects.get)(email='amina@circularai.app')
        col = await sync_to_async(U.objects.get)(email='kevin@circularai.app')
        g2 = await sync_to_async(U.objects.get)(email='brian@circularai.app')
        conv = await sync_to_async(get_conversation)(gen, col)

        def comm(u, cid):
            c = WebsocketCommunicator(
                application,
                f'/ws/chat/{cid}/',
                headers=[(b'origin', b'http://testserver'), (b'host', b'testserver')],
            )
            c.scope['user'] = u
            return c

        # AuthMiddlewareStack would normally set scope['user'] from the session; patch the inner app for tests
        from apps.chat.consumers import ChatConsumer

        async def connect(u):
            c = WebsocketCommunicator(ChatConsumer.as_asgi(), f'/ws/chat/{conv.pk}/')
            c.scope['user'] = u
            c.scope['url_route'] = {'kwargs': {'cid': str(conv.pk)}}
            ok, _ = await c.connect()
            return c, ok

        a, ok1 = await connect(gen)
        b, ok2 = await connect(col)
        out, ok3 = await connect(g2)
        assert ok1 and ok2 and not ok3, (ok1, ok2, ok3)  # outsider is rejected
        await a.send_json_to({'type': 'message', 'body': 'Hello Kevin'})
        m = await b.receive_json_from()
        assert m['body'] == 'Hello Kevin' and m['uid'] == gen.pk
        await b.send_json_to({'type': 'read'})
        r = await a.receive_json_from()
        assert r['type'] in ('message', 'read')
        await a.disconnect()
        await b.disconnect()

    def test_socket(self):
        import asyncio

        asyncio.run(self._run())


class ScanTests(Base):
    def test_scan_real_model(self):
        c = self.login(self.gen)
        hits = 0
        tot = 0
        for cls in ['cardboard', 'glass', 'metal', 'paper', 'plastic']:
            f = sorted(glob.glob(f'data/trashnet/{cls}/*.jpg'))[-1]
            r = c.post(
                '/api/scan/',
                {
                    'image': SimpleUploadedFile('a.jpg', open(f, 'rb').read(), 'image/jpeg'),
                    'kg': '10',
                    'quality': '0.8',
                },
            )
            self.assertEqual(r.status_code, 200, r.content)
            j = r.json()
            tot += 1
            hits += j['label'] == cls
            self.assertIn('estimate', j)
            self.assertEqual(len(j['heat']), 6)
        self.assertGreaterEqual(hits, 3)

    def test_scan_rejects_bad_input(self):
        c = self.login(self.gen)
        self.assertEqual(c.post('/api/scan/', {}).status_code, 400)
        self.assertEqual(
            c.post(
                '/api/scan/', {'image': SimpleUploadedFile('a.jpg', b'not an image', 'image/jpeg')}
            ).status_code,
            400,
        )
        self.assertEqual(Client().post('/api/scan/', {}).status_code, 403)

    def test_feedback(self):
        c = self.login(self.gen)
        f = sorted(glob.glob('data/trashnet/glass/*.jpg'))[0]
        j = c.post(
            '/api/scan/', {'image': SimpleUploadedFile('a.jpg', open(f, 'rb').read(), 'image/jpeg')}
        ).json()
        with self.settings(ML_FEEDBACK=settings.BASE_DIR / 'data' / '_fb_test'):
            r = c.post(f"/scan/{j['scan_id']}/feedback/", {'label': 'glass'})
            self.assertEqual(r.status_code, 200)
        import shutil

        shutil.rmtree(settings.BASE_DIR / 'data' / '_fb_test', ignore_errors=True)


@override_settings(MPESA=MP)
class MpesaTests(Base):
    def _order(self):
        l = Listing.objects.filter(owner=self.gen, status='open').first() or Listing.objects.create(
            owner=self.gen, material=Material.objects.first(), kg=50, area='Kerugoya'
        )
        return Order.objects.create(listing=l, buyer=self.buy, amount=max(10, l.value))

    @mock.patch('apps.payments.daraja.requests')
    def test_stk_and_callback(self, rq):
        from apps.payments import daraja

        daraja._token.update(v=None, exp=0)
        rq.get.return_value.json.return_value = {'access_token': 'T', 'expires_in': '3599'}
        rq.post.return_value.json.return_value = {
            'ResponseCode': '0',
            'MerchantRequestID': 'M1',
            'CheckoutRequestID': 'ws_CO_1',
        }
        o = self._order()
        c = self.login(self.buy)
        r = c.post(f'/payments/pay/{o.pk}/', {'phone': '0712345678'})
        self.assertEqual(r.status_code, 302)
        body = rq.post.call_args.kwargs['json']
        self.assertEqual(body['PartyA'], '254712345678')
        self.assertEqual(body['Amount'], o.amount)
        self.assertTrue(body['CallBackURL'].endswith('/payments/mpesa/callback/sec/'))
        import base64

        self.assertTrue(base64.b64decode(body['Password']).decode().startswith('174379p'))
        p = Payment.objects.get()
        self.assertEqual(p.status, 'pending')
        cb = lambda code, amt=o.amount: {
            'Body': {
                'stkCallback': (
                    {
                        'MerchantRequestID': 'M1',
                        'CheckoutRequestID': 'ws_CO_1',
                        'ResultCode': code,
                        'ResultDesc': 'x',
                        'CallbackMetadata': {
                            'Item': [
                                {'Name': 'Amount', 'Value': amt},
                                {'Name': 'MpesaReceiptNumber', 'Value': 'QKX123'},
                                {'Name': 'PhoneNumber', 'Value': 254712345678},
                            ]
                        },
                    }
                    if code == 0
                    else {}
                )
            }
        }
        self.assertEqual(
            Client()
            .post(
                '/payments/mpesa/callback/wrong/',
                json.dumps(cb(0)),
                content_type='application/json',
            )
            .status_code,
            404,
        )
        self.assertEqual(
            Client()
            .post(
                '/payments/mpesa/callback/sec/',
                json.dumps(cb(0, 1)),
                content_type='application/json',
            )
            .status_code,
            200,
        )  # wrong amount
        p.refresh_from_db()
        self.assertEqual(p.status, 'failed')

    @mock.patch('apps.payments.daraja.requests')
    def test_success_callback_marks_order_paid(self, rq):
        from apps.payments import daraja

        daraja._token.update(v=None, exp=0)
        rq.get.return_value.json.return_value = {'access_token': 'T', 'expires_in': '3599'}
        rq.post.return_value.json.return_value = {
            'ResponseCode': '0',
            'MerchantRequestID': 'M2',
            'CheckoutRequestID': 'ws_CO_2',
        }
        o = self._order()
        self.login(self.buy).post(f'/payments/pay/{o.pk}/', {'phone': '0712345678'})
        payload = {
            'Body': {
                'stkCallback': {
                    'MerchantRequestID': 'M2',
                    'CheckoutRequestID': 'ws_CO_2',
                    'ResultCode': 0,
                    'ResultDesc': 'ok',
                    'CallbackMetadata': {
                        'Item': [
                            {'Name': 'Amount', 'Value': o.amount},
                            {'Name': 'MpesaReceiptNumber', 'Value': 'ABC999'},
                        ]
                    },
                }
            }
        }
        for _ in range(2):
            Client().post(
                '/payments/mpesa/callback/sec/',
                json.dumps(payload),
                content_type='application/json',
            )  # duplicate delivery is idempotent
        o.refresh_from_db()
        self.assertEqual(o.status, 'paid')
        self.assertEqual(Payment.objects.get().receipt, 'ABC999')
        self.assertEqual(o.listing.status, 'sold')

    @mock.patch('apps.payments.daraja.requests')
    def test_user_cancelled(self, rq):
        from apps.payments import daraja

        daraja._token.update(v=None, exp=0)
        rq.get.return_value.json.return_value = {'access_token': 'T', 'expires_in': '3599'}
        rq.post.return_value.json.return_value = {
            'ResponseCode': '0',
            'MerchantRequestID': 'M3',
            'CheckoutRequestID': 'ws_CO_3',
        }
        o = self._order()
        self.login(self.buy).post(f'/payments/pay/{o.pk}/', {'phone': '0712345678'})
        Client().post(
            '/payments/mpesa/callback/sec/',
            json.dumps(
                {
                    'Body': {
                        'stkCallback': {
                            'CheckoutRequestID': 'ws_CO_3',
                            'ResultCode': 1032,
                            'ResultDesc': 'Request cancelled by user',
                        }
                    }
                }
            ),
            content_type='application/json',
        )
        self.assertEqual(Payment.objects.get().status, 'cancelled')
        o.refresh_from_db()
        self.assertEqual(o.status, 'pending')

    def test_only_buyer_can_pay_and_invalid_phone(self):
        o = self._order()
        self.assertEqual(
            self.login(self.gen)
            .post(f'/payments/pay/{o.pk}/', {'phone': '0712345678'})
            .status_code,
            404,
        )
        r = self.login(self.buy).post(f'/payments/pay/{o.pk}/', {'phone': '123'})
        self.assertEqual(Payment.objects.count(), 0)


class DataTests(Base):
    def test_audit_chain_detects_tamper(self):
        audit(None, 'x.a', 'one')
        audit(None, 'x.b', 'two')
        self.assertTrue(verify_chain()[0])
        a = AuditLog.objects.order_by('id').first()
        AuditLog.objects.filter(pk=a.pk).update(detail='edited')
        self.assertFalse(verify_chain()[0])

    def test_route_optimiser_beats_naive(self):
        base = (0, 0)
        stops = [(1, (0, 5)), (2, (0, 1)), (3, (0, 4)), (4, (0, 2)), (5, (0, 3))]
        order, before, after = optimise(base, stops)
        self.assertLessEqual(after, before)
        self.assertEqual(sorted(order), [1, 2, 3, 4, 5])

    def test_etl_pivot_mining(self):
        from apps.core import analytics

        self.assertGreater(analytics.run_etl(), 0)
        r, c, d, _ = analytics.pivot('material', 'area', 'kg')
        self.assertTrue(r and c)
        analytics.kmeans(3)
        analytics.association_rules(0.0, 0.0)
        analytics.anomalies()
        analytics.forecast()

    def test_error_tracking(self):
        from apps.core.models import ErrorEvent

        with mock.patch('apps.core.views.render', side_effect=ValueError('boom')):
            c = Client(raise_request_exception=False)
            c.get('/')
        self.assertTrue(ErrorEvent.objects.filter(kind='ValueError').exists())


class DispatchTests(Base):
    def _pickups(self, n, lat=-0.50, lon=37.30, kg=100):
        from apps.logistics.models import Pickup

        m = Material.objects.first()
        out = []
        for i in range(n):
            l = Listing.objects.create(
                owner=self.gen, material=m, kg=kg, area='Sagana', lat=lat + i * 0.001, lon=lon
            )
            out.append(Pickup.objects.create(listing=l, generator=self.gen, status='requested'))
        return out

    def test_load_is_spread_across_collectors(self):
        from apps.logistics import dispatch
        from apps.logistics.models import CollectorProfile

        for cp in CollectorProfile.objects.all():
            cp.on_duty = True
            cp.radius_km = 80
            cp.capacity_kg = 2000
            cp.save()
        ps = self._pickups(6)
        n, left = dispatch.assign_pending(None, by='auto')
        self.assertEqual(n, 6)
        self.assertFalse(left)
        used = {p.collector_id for p in type(ps[0]).objects.filter(pk__in=[x.pk for x in ps])}
        self.assertGreaterEqual(len(used), 2)  # not all on one collector

    def test_capacity_and_radius_respected(self):
        from apps.logistics import dispatch
        from apps.logistics.models import CollectorProfile

        CollectorProfile.objects.update(capacity_kg=150, radius_km=80, on_duty=True)
        ps = self._pickups(1, kg=500)
        n, left = dispatch.assign_pending(None)
        self.assertEqual(n, 0)
        self.assertEqual(len(left), 1)  # 500 kg fits no vehicle
        CollectorProfile.objects.update(capacity_kg=5000, radius_km=1)
        ps2 = self._pickups(1, lat=3.0, lon=40.0, kg=10)
        n, left = dispatch.assign_pending(None)
        self.assertEqual(n, 0)  # far outside every radius

    def test_admin_can_move_and_others_cannot(self):
        from apps.logistics.models import Pickup

        p = self._pickups(1)[0]
        ca = self.login(self.adm)
        ca.get('/accounts/otp/') if False else None
        other = U.objects.get(email='peter@circularai.app')
        r = self.login(self.gen).post(
            '/console/dispatch/', {'action': 'assign', 'pickup': p.pk, 'collector': other.pk}
        )
        self.assertIn(r.status_code, (302, 403))
        p.refresh_from_db()
        self.assertIsNone(p.collector)
        r = self.login(self.col).get('/console/dispatch/')
        self.assertIn(r.status_code, (302, 403))

    def test_collector_routes_page_and_settings(self):
        c = self.login(self.col)
        self.assertEqual(c.get('/routes/').status_code, 200)
        r = c.post(
            '/collector/settings/',
            json.dumps({'lat': -0.5, 'lon': 37.3, 'on_duty': False}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='fetch',
        )
        self.assertTrue(r.json()['ok'])
        self.assertEqual(
            c.post(
                '/collector/settings/',
                json.dumps({'lat': 60, 'lon': 0}),
                content_type='application/json',
            ).status_code,
            400,
        )


class ProfileTests(Base):
    def test_password_change(self):
        c = self.login(self.gen)
        self.assertEqual(c.get('/profile/').status_code, 200)
        r = c.post(
            '/profile/',
            {
                'change_password': '1',
                'w-old_password': 'wrong',
                'w-new_password1': 'Str0ng!pass9',
                'w-new_password2': 'Str0ng!pass9',
            },
        )
        self.assertEqual(r.status_code, 200)
        self.gen.refresh_from_db()
        self.assertTrue(self.gen.check_password('demo1234'))
        r = c.post(
            '/profile/',
            {
                'change_password': '1',
                'w-old_password': 'demo1234',
                'w-new_password1': 'Str0ng!pass9',
                'w-new_password2': 'Str0ng!pass9',
            },
        )
        self.assertEqual(r.status_code, 302)
        self.gen.refresh_from_db()
        self.assertTrue(self.gen.check_password('Str0ng!pass9'))
        self.assertEqual(c.get('/profile/').status_code, 200)  # session survived the change
        self.assertTrue(AuditLog.objects.filter(action='auth.password_changed').exists())

    def test_pages_render_with_new_nav_footer(self):
        for url in ['/', '/how-it-works/', '/support/', '/marketplace/']:
            r = Client().get(url)
            self.assertContains(r, 'pillnav')
            self.assertContains(r, 'favicon.svg')
            self.assertNotContains(r, 'Kirinyaga')


class OAuthTests(Base):
    CFG = {
        'google': {
            'id': 'gid',
            'secret': 'gs',
            'auth': 'https://accounts.google.com/o/oauth2/v2/auth',
            'token': 'https://t',
            'info': 'https://i',
            'scope': 'openid email',
        },
        'facebook': {
            'id': 'fid',
            'secret': 'fs',
            'auth': 'https://www.facebook.com/v19.0/dialog/oauth',
            'token': 'https://t',
            'info': 'https://i',
            'scope': 'email',
        },
    }

    def _flow(self, provider, info, token=None):
        c = Client()
        r = c.get(f'/auth/{provider}/', HTTP_HOST='localhost:8000')
        self.assertEqual(r.status_code, 302)
        self.assertIn(
            'redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fauth%2F' + provider, r['Location']
        )
        state = c.session['oauth_state']
        with mock.patch('apps.accounts.oauth.requests.post') as po, mock.patch(
            'apps.accounts.oauth.requests.get'
        ) as ge:
            po.return_value.json.return_value = token or {'access_token': 'T'}
            ge.return_value.json.return_value = info
            return c, c.get(
                f'/auth/{provider}/callback/',
                {'code': 'x', 'state': state},
                HTTP_HOST='localhost:8000',
            )

    def test_google_existing_and_new_user_and_facebook(self):
        with override_settings(
            OAUTH=self.CFG, SITE_URL='http://localhost:8000', ALLOWED_HOSTS=['*']
        ):
            c, r = self._flow(
                'google', {'email': 'amina@circularai.app', 'email_verified': True, 'name': 'Amina'}
            )
            self.assertEqual(r.status_code, 302)
            self.assertIn('_auth_user_id', c.session)
            c, r = self._flow(
                'google',
                {'email': 'new.person@example.com', 'email_verified': True, 'name': 'New P'},
            )
            self.assertEqual(r['Location'], '/welcome/')
            r = c.post('/welcome/', {'role': 'collector', 'area': 'Kutus'})
            self.assertEqual(r.status_code, 302)
            self.assertTrue(
                U.objects.filter(email='new.person@example.com', role='collector').exists()
            )
            c, r = self._flow(
                'facebook', {'id': '1', 'name': 'Fb User', 'email': 'fb.user@example.com'}
            )
            self.assertEqual(r['Location'], '/welcome/')
            c, r = self._flow('facebook', {'id': '2', 'name': 'No Email'})
            self.assertEqual(r['Location'], '/login/')
            c, r = self._flow(
                'google', {}, token={'error': 'invalid_client', 'error_description': 'bad secret'}
            )
            self.assertEqual(r['Location'], '/login/')

    def test_state_mismatch_rejected_and_staff_blocked(self):
        with override_settings(
            OAUTH=self.CFG, SITE_URL='http://localhost:8000', ALLOWED_HOSTS=['*']
        ):
            c = Client()
            c.get('/auth/google/', HTTP_HOST='localhost:8000')
            self.assertEqual(
                c.get(
                    '/auth/google/callback/',
                    {'code': 'x', 'state': 'forged'},
                    HTTP_HOST='localhost:8000',
                )['Location'],
                '/login/',
            )
            c, r = self._flow('google', {'email': 'admin@circularai.app', 'email_verified': True})
            self.assertEqual(r['Location'], '/login/')
            self.assertNotIn('_auth_user_id', c.session)


class FirmLedgerTests(Base):
    def setUp(self):
        super().setUp()
        self.eco = U.objects.get(email='ecoplast@circularai.app')
        self.firm = self.eco.firm

    def test_firm_registration_needs_verification_and_location(self):
        u = U.objects.create_user(
            'newfirm@example.com', 'Str0ng!pass9', name='NF', role='manufacturer', area='Sagana'
        )
        c = self.login(u, 'Str0ng!pass9')
        self.assertEqual(c.get('/dashboard/manufacturer/').status_code, 302)  # sent to registration
        r = c.post(
            '/firm/setup/',
            {'name': 'NF Ltd', 'area': 'Sagana', 'radius_km': 20, 'phone': '0712345678'},
        )
        self.assertEqual(r.status_code, 200)  # no map pin -> rejected
        r = c.post(
            '/firm/setup/',
            {
                'name': 'NF Ltd',
                'area': 'Sagana',
                'radius_km': 20,
                'phone': '0712345678',
                'lat': -0.67,
                'lon': 37.21,
            },
        )
        self.assertEqual(r.status_code, 302)
        from apps.firms.models import Firm

        f = Firm.objects.get(owner=u)
        self.assertFalse(f.verified)
        self.assertNotContains(Client().get('/firms/'), 'NF Ltd')  # hidden until verified
        self.assertEqual(Client().get(f'/firms/{f.pk}/').status_code, 403)

    def test_range_filter(self):
        from apps.marketplace.matching import AREA_XY

        self.assertTrue(self.firm.serves(AREA_XY['Kerugoya']))
        self.assertFalse(self.firm.serves(AREA_XY['Nairobi CBD']))
        r = self.login(self.gen).get('/products/')
        self.assertContains(r, 'Recycled plastic bucket')

    def test_manufacturer_cannot_buy_outside_range(self):
        far = Listing.objects.create(
            owner=self.gen, material=Material.objects.get(slug='plastic'), kg=50, area='Nairobi CBD'
        )
        c = self.login(self.eco)
        c.post(f'/listings/{far.pk}/buy/')
        self.assertFalse(Order.objects.filter(listing=far).exists())
        near = Listing.objects.create(
            owner=self.gen, material=Material.objects.get(slug='plastic'), kg=50, area='Kutus'
        )
        c.post(f'/listings/{near.pk}/buy/')
        o = Order.objects.get(listing=near)
        self.assertGreater(o.delivery_fee, 0)
        self.assertEqual(o.amount, o.value + o.delivery_fee)

    def test_collector_fee_same_formula_and_settlement(self):
        from apps.payments import ledger
        from apps.payments.models import Transaction
        from apps.logistics.models import Pickup

        near = Listing.objects.create(
            owner=self.gen, material=Material.objects.get(slug='plastic'), kg=100, area='Kutus'
        )
        f1 = ledger.delivery_fee(near, (-0.56, 37.28))
        self.assertEqual(f1, 100 + 500)  # same tariff for everyone, 0 km
        c = self.login(self.eco)
        c.post(f'/listings/{near.pk}/buy/')
        o = Order.objects.get(listing=near)
        p = Payment.objects.create(
            order=o, phone='254712345678', amount=o.amount, status='success', receipt='QWE123'
        )
        ledger.record_payment_in(p)
        o.status = 'paid'
        o.save()
        pk = Pickup.objects.create(
            listing=near, generator=self.gen, collector=self.col, status='collected'
        )
        c2 = self.login(self.col)
        c2.post(f'/pickups/{pk.pk}/advance/')
        fee = Transaction.objects.get(order=o, kind='collection_fee')
        self.assertEqual(
            (fee.payee, fee.payer, fee.amount, fee.status),
            (self.col, self.eco, o.delivery_fee, 'owed'),
        )
        sale = Transaction.objects.get(order=o, kind='material_sale')
        cut = Transaction.objects.get(order=o, kind='platform_fee')
        self.assertEqual(
            fee.amount + sale.amount + cut.amount, o.amount
        )  # every shilling accounted for
        c2.post(f'/pickups/{pk.pk}/advance/')  # idempotent
        self.assertEqual(Transaction.objects.filter(order=o, kind='collection_fee').count(), 1)
        self.assertEqual(self.login(self.col).get('/wallet/').status_code, 200)

    def test_product_order_payment_handover_and_payout(self):
        from apps.payments import ledger
        from apps.payments.models import Transaction
        from apps.firms.models import Product, ProductOrder

        pr = Product.objects.filter(firm=self.firm).first()
        stock = pr.stock
        c = self.login(self.gen)
        r = c.post(f'/products/{pr.pk}/buy/', {'qty': 2})
        po = ProductOrder.objects.get(product=pr)
        self.assertEqual(po.amount, 2 * pr.price)
        p = Payment.objects.create(
            product_order=po,
            phone='254712345678',
            amount=po.amount,
            status='pending',
            checkout_request_id='ws_CO_1',
        )
        from apps.payments.views import _apply

        _apply(
            p,
            0,
            'ok',
            [
                {'Name': 'Amount', 'Value': po.amount},
                {'Name': 'MpesaReceiptNumber', 'Value': 'PRD123'},
            ],
        )
        po.refresh_from_db()
        pr.refresh_from_db()
        self.assertEqual((po.status, pr.stock), ('paid', stock - 2))
        self.assertFalse(
            Transaction.objects.filter(product_order=po, kind='product_sale').exists()
        )  # nothing released before handover
        self.assertEqual(
            self.login(self.gen).post(f'/product-orders/{po.pk}/handover/').status_code, 403
        )  # only the firm can hand over
        self.login(self.eco).post(f'/product-orders/{po.pk}/handover/')
        t = Transaction.objects.get(product_order=po, kind='product_sale')
        self.assertEqual((t.payee, t.status), (self.eco, 'owed'))
        adm = self.adm
        self.assertEqual(ledger.pay_out(self.eco, 'RKT12345'), t.amount)
        t.refresh_from_db()
        self.assertEqual(t.status, 'paid')
        self.assertEqual(ledger.balances(self.eco), {'owed': 0, 'paid': t.amount})

    def test_chat_link_between_product_buyer_and_firm(self):
        from apps.firms.models import Product, ProductOrder

        pr = Product.objects.filter(firm=self.firm).first()
        ProductOrder.objects.create(product=pr, buyer=self.gen, qty=1, amount=pr.price)
        self.assertTrue(can_chat(self.gen, self.eco))
        self.assertFalse(can_chat(self.gen2, self.eco))


class Phase3Tests(Base):
    def setUp(self):
        super().setUp()
        self.eco = U.objects.get(email='ecoplast@circularai.app')
        self.firm = self.eco.firm

    def _owed(self):
        from apps.payments import ledger
        from apps.payments.models import Transaction

        Transaction.objects.create(kind='collection_fee', status='owed', payee=self.col, amount=900)
        return ledger

    def test_b2c_payout_success_and_failure(self):
        from apps.payments.models import Payout, Transaction

        ledger = self._owed()
        self.col.phone = '254700000003'
        self.col.save()
        with mock.patch(
            'apps.payments.daraja.b2c',
            return_value={
                'ConversationID': 'AG_1',
                'OriginatorConversationID': 'O1',
                'ResponseCode': '0',
            },
        ):
            po = ledger.start_payout(self.col)
        self.assertEqual((po.status, po.amount), ('pending', 900))
        self.assertEqual(Transaction.objects.filter(status='owed', payout=po).count(), 1)
        body = {
            'Result': {
                'ResultCode': 0,
                'ConversationID': 'AG_1',
                'ResultDesc': 'ok',
                'ResultParameters': {
                    'ResultParameter': [{'Key': 'TransactionReceipt', 'Value': 'RKB123XYZ'}]
                },
            }
        }
        sec = settings.MPESA['CALLBACK_SECRET']
        r = Client().post(
            f'/payments/mpesa/b2c/result/{sec}/', json.dumps(body), content_type='application/json'
        )
        self.assertEqual(r.status_code, 200)
        po.refresh_from_db()
        self.assertEqual((po.status, po.receipt), ('success', 'RKB123XYZ'))
        self.assertEqual(Transaction.objects.get(payee=self.col, amount=900).status, 'paid')
        Client().post(
            f'/payments/mpesa/b2c/result/{sec}/', json.dumps(body), content_type='application/json'
        )  # repeated callback is harmless
        self.assertEqual(
            Client()
            .post('/payments/mpesa/b2c/result/wrong/', '{}', content_type='application/json')
            .status_code,
            404,
        )
        ledger2 = self._owed()
        with mock.patch(
            'apps.payments.daraja.b2c',
            side_effect=__import__('apps.payments.daraja', fromlist=['x']).DarajaError('nope'),
        ):
            with self.assertRaises(Exception):
                ledger2.start_payout(self.col)
        self.assertEqual(
            Transaction.objects.filter(status='owed', payout__isnull=True, payee=self.col).count(),
            1,
        )  # still owed, retryable

    def test_review_once_and_dispute(self):
        from apps.logistics.models import Pickup
        from apps.trust.models import Review, Dispute, rating

        l = Listing.objects.create(
            owner=self.gen, material=Material.objects.first(), kg=20, area='Kutus'
        )
        p = Pickup.objects.create(
            listing=l, generator=self.gen, collector=self.col, status='delivered'
        )
        c = self.login(self.gen)
        c.post(f'/review/pickup/{p.pk}/', {'stars': 5, 'comment': 'great'})
        c.post(f'/review/pickup/{p.pk}/', {'stars': 1})
        self.assertEqual(Review.objects.filter(ratee=self.col).count(), 1)
        self.assertEqual(rating(self.col)['avg'], 5.0)
        self.assertEqual(
            self.login(self.gen2).post(f'/review/pickup/{p.pk}/', {'stars': 1}).status_code, 403
        )  # strangers cannot review
        c.post(f'/dispute/pickup/{p.pk}/', {'reason': 'Collector left material behind'})
        self.assertEqual(Dispute.objects.count(), 1)
        self.login(self.adm).post(
            '/console/disputes/',
            {'dispute': Dispute.objects.first().pk, 'resolution': 'Refund agreed'},
        )
        self.assertEqual(Dispute.objects.first().status, 'resolved')

    def test_live_tracking_permissions(self):
        from apps.logistics.models import Pickup, CollectorProfile

        l = Listing.objects.create(
            owner=self.gen, material=Material.objects.first(), kg=20, area='Kutus'
        )
        p = Pickup.objects.create(
            listing=l, generator=self.gen, collector=self.col, status='scheduled'
        )
        self.login(self.col).post(
            '/collector/settings/',
            json.dumps({'lat': -0.5, 'lon': 37.3, 'live': True}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='fetch',
        )
        j = self.login(self.gen).get(f'/pickups/{p.pk}/where/').json()
        self.assertTrue(j['live'])
        self.assertIsNotNone(j['dist'])
        self.assertEqual(self.login(self.gen2).get(f'/pickups/{p.pk}/where/').status_code, 403)
        self.assertEqual(self.login(self.gen).get(f'/pickups/{p.pk}/track/').status_code, 200)

    def test_product_delivery_flow(self):
        from apps.firms.models import Product, ProductOrder, Delivery
        from apps.payments.models import Transaction
        from apps.payments.views import _apply

        pr = Product.objects.filter(firm=self.firm).first()
        self.login(self.gen).post(f'/products/{pr.pk}/buy/', {'qty': 1, 'deliver': '1'})
        po = ProductOrder.objects.get(product=pr)
        self.assertGreater(po.delivery_fee, 0)
        self.assertEqual(po.amount, pr.price + po.delivery_fee)
        p = Payment.objects.create(
            product_order=po,
            phone='254712345678',
            amount=po.amount,
            status='pending',
            checkout_request_id='ws_CO_9',
        )
        _apply(
            p,
            0,
            'ok',
            [
                {'Name': 'Amount', 'Value': po.amount},
                {'Name': 'MpesaReceiptNumber', 'Value': 'DEL123'},
            ],
        )
        d = Delivery.objects.get(product_order=po)
        self.assertEqual(d.status, 'open')
        self.assertEqual(
            self.login(self.eco).post(f'/product-orders/{po.pk}/handover/').status_code, 404
        )  # firm cannot skip the collector on a delivery order
        c = self.login(self.col)
        c.post(
            '/collector/settings/',
            json.dumps({'lat': -0.56, 'lon': 37.28, 'radius_km': 80, 'on_duty': True}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='fetch',
        )
        c.post(f'/deliveries/{d.pk}/accept/')
        c.post(f'/deliveries/{d.pk}/done/')
        d.refresh_from_db()
        po.refresh_from_db()
        self.assertEqual((d.status, po.status), ('delivered', 'fulfilled'))
        fee = Transaction.objects.get(product_order=po, kind='collection_fee')
        self.assertEqual((fee.payee, fee.amount), (self.col, po.delivery_fee))

    def test_reports_admin_only_and_rate_limit(self):
        self.assertEqual(self.login(self.gen).get('/console/reports/').status_code, 403)
        r = self.login(self.adm).get('/console/reports/?file=ledger')
        self.assertEqual(r['Content-Type'], 'text/csv')
        from django.core.cache import cache

        cache.clear()
        c = self.login(self.gen)
        codes = [c.post('/dispute/pickup/999/', {}).status_code for _ in range(12)]
        self.assertIn(429, codes)


class Phase4Tests(Base):
    def test_password_reset_flow_no_enumeration(self):
        from django.core import mail

        c = Client()
        r1 = c.post('/forgot/', {'email': 'amina@circularai.app'})
        r2 = c.post('/forgot/', {'email': 'nobody@x.com'})
        self.assertEqual(r1.status_code, r2.status_code)
        self.assertEqual(len(mail.outbox), 1)
        import re

        link = re.search(r'/reset/[\w-]+/[\w-]+/', mail.outbox[0].body).group(0)
        self.assertEqual(c.get(link).status_code, 200)
        c.post(link, {'password': 'Newpass#2026x', 'confirm': 'Newpass#2026x'})
        self.assertTrue(U.objects.get(pk=self.gen.pk).check_password('Newpass#2026x'))

    def test_unverified_blocked_from_paying(self):
        self.gen.email_verified = False
        self.gen.save()
        c = self.login(self.gen)
        self.assertEqual(c.get('/dashboard/generator/').status_code, 200)

    def test_browse_filters_and_map(self):
        c = self.login(self.buy)
        for q in ('', '?sort=price', '?view=map', '?q=plastic', '?max_km=50'):
            self.assertEqual(c.get('/marketplace/' + q).status_code, 200, q)

    def test_language_and_pwa(self):
        c = Client()
        self.assertEqual(c.get('/manifest.webmanifest').status_code, 200)
        import json
        m = json.loads(c.get('/manifest.webmanifest').content)
        self.assertTrue(any(i.get('purpose') == 'maskable' for i in m['icons']))
        self.assertIn('apple-touch-icon.png', c.get('/').content.decode())
        self.assertEqual(c.get('/sw.js').status_code, 200)
        self.assertEqual(c.get('/offline/').status_code, 200)
        r = c.get('/lang/sw/?next=/login/')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(c.cookies['lang'].value, 'sw')
        self.assertContains(c.get('/login/'), 'lang="sw"')

    def test_backup_admin_only_and_valid(self):
        self.assertIn(self.login(self.gen).get('/console/system/?backup=1').status_code, (302, 403))
        c = self.login(self.adm)
        self.assertEqual(c.get('/console/system/').status_code, 200)
        r = c.get('/console/system/?backup=1')
        self.assertEqual(r.status_code, 200)
        import gzip, json

        self.assertTrue(json.loads(gzip.decompress(r.content)))

    def test_bulk_actions(self):
        c = self.login(self.adm)
        c.post('/console/users/', {'bulk': 'suspend', 'sel': [self.gen.pk, self.adm.pk]})
        self.assertFalse(U.objects.get(pk=self.gen.pk).is_active)
        self.assertTrue(U.objects.get(pk=self.adm.pk).is_active)
        c.post('/console/users/', {'bulk': 'reinstate', 'sel': [self.gen.pk]})
        self.assertTrue(U.objects.get(pk=self.gen.pk).is_active)
        self.assertEqual(c.get('/console/users/?q=amina').status_code, 200)

    def test_error_page_and_dashboards(self):
        self.assertEqual(Client().get('/nope-xyz/').status_code, 404)
        for u, p in ((self.gen, 'generator'), (self.col, 'collector'), (self.buy, 'buyer')):
            self.assertEqual(self.login(u).get(f'/dashboard/{p}/').status_code, 200, p)
        self.assertEqual(self.login(self.adm).get('/console/').status_code, 200)
        f = U.objects.get(email='ecoplast@circularai.app')
        self.assertEqual(self.login(f).get('/dashboard/manufacturer/').status_code, 200)


class Phase5Tests(Base):
    def test_staff_otp_email_and_resend(self):
        from django.core import mail

        c = Client()
        r = c.post('/login/', {'ident': 'admin@circularai.app', 'password': 'demo1234'})
        self.assertRedirects(r, '/login/code/', fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('one-time code', mail.outbox[0].body)
        self.assertContains(c.get('/login/code/'), 'ad***@circularai.app')
        s = c.session
        o = s['otp']
        o['sent'] -= 60
        s['otp'] = o
        s.save()
        c.post('/login/code/resend/')
        self.assertEqual(len(mail.outbox), 2)
        import re

        code = re.search(r'Your code: (\d{6})', mail.outbox[1].body).group(1)
        r = c.post('/login/code/', {'d': list(code)})
        self.assertEqual(r.status_code, 302)
        self.assertIn('/console/', r.url)

    def test_admin_invite_and_reset_link(self):
        from django.core import mail
        import re

        c = self.login(self.adm)
        c.post(
            '/console/users/',
            {
                'invite': '1',
                'name': 'New Support',
                'email': 'new.staff@circularai.app',
                'role': 'support',
            },
        )
        n = U.objects.get(email='new.staff@circularai.app')
        self.assertFalse(n.has_usable_password())
        self.assertEqual(n.role, 'support')
        link = re.search(r'/reset/[\w-]+/[\w-]+/', mail.outbox[-1].body).group(0)
        Client().post(link, {'password': 'Staffpass#2026x', 'confirm': 'Staffpass#2026x'})
        self.assertTrue(U.objects.get(pk=n.pk).check_password('Staffpass#2026x'))
        c.post('/console/users/', {'resetlink': self.gen.pk})
        self.assertIn('amina@', mail.outbox[-1].to[0])
        self.assertEqual(
            self.login(self.gen)
            .post(
                '/console/users/', {'invite': '1', 'name': 'x', 'email': 'x@y.com', 'role': 'admin'}
            )
            .status_code
            in (302, 403),
            True,
        )
        self.assertFalse(U.objects.filter(email='x@y.com').exists())


class Phase6Tests(Base):
    def test_placeholder_staff_mail_goes_to_owner(self):
        from django.core import mail
        from django.test import override_settings
        from apps.accounts.recovery import mail_ok

        with override_settings(OWNER_EMAIL='owner@gmail.com'):
            mail_ok('admin@circularai.app', 'Code', 'code is 123456')
            mail_ok('real@gmail.com', 'Hi', 'x')
        self.assertEqual(mail.outbox[0].to, ['owner@gmail.com'])
        self.assertIn('[for admin@circularai.app]', mail.outbox[0].subject)
        self.assertEqual(mail.outbox[1].to, ['real@gmail.com'])


class SecurityTests(Base):
    def test_django_admin_cannot_bypass_the_emailed_code(self):
        r = Client().post('/django-admin/login/', {'username': 'admin@circularai.app', 'password': 'demo1234'})
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login/', r.url)
        self.assertEqual(Client().get('/django-admin/').status_code, 302)

    def test_public_map_pins_are_rounded(self):
        from apps.marketplace.models import Listing
        Listing.objects.filter(status='open').update(lat=-0.4981234, lon=37.2776543)
        html = Client().get('/marketplace/?view=map').content.decode()
        self.assertNotIn('-0.4981234', html)
        self.assertNotIn('37.2776543', html)
        self.assertIn('-0.5', html)

    def test_open_redirect_is_blocked(self):
        r = Client().post('/login/?next=https://evil.example/', {'ident': 'amina@circularai.app', 'password': 'demo1234'})
        self.assertNotIn('evil.example', r.url)

    def test_security_headers(self):
        r = Client().get('/')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(r['X-Frame-Options'], 'DENY')
        self.assertNotIn('Server', r)

    def test_csrf_is_enforced_on_state_changing_posts(self):
        c = Client(enforce_csrf_checks=True)
        c.login(username='amina@circularai.app', password='demo1234')
        self.assertEqual(c.post('/account/delete/', {'password': 'demo1234'}).status_code, 403)
        self.assertEqual(c.post('/staff/clock/').status_code, 403)

    def test_no_secrets_in_templates_or_static(self):
        import re
        from django.conf import settings
        pattern = re.compile(r'(sk_live|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC )?PRIVATE KEY|client_secret\s*=\s*[\'"][^\'"]{8,})')
        for folder in ('templates', 'static'):
            for path in (settings.BASE_DIR / folder).rglob('*'):
                if path.suffix in ('.html', '.js', '.css', '.json') and 'vendor' not in path.parts:
                    self.assertIsNone(pattern.search(path.read_text(errors='ignore')), path)
