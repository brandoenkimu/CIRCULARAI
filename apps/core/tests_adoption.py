from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.api.models import ApiToken, AppInstall, AppRelease
from apps.social.models import Post, Report
from . import adoption
from .middleware import ErrorTrackingMiddleware
from .models import AdoptionReminder, ErrorEvent, Notification


def mk(email, role):
    return User.objects.create_user(email, 'pw12345678', name=email.split('@')[0], role=role, email_verified=True)


class AdoptionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.adm, self.dev = mk('adm@x.com', 'admin'), mk('dev@x.com', 'developer')
        self.gen, self.col = mk('gen@x.com', 'generator'), mk('col@x.com', 'collector')
        self.H = lambda u: {'HTTP_AUTHORIZATION': f'Bearer {ApiToken.issue(u)}'}

    # ---------------------------------------------------------------- app install + update prompt
    def test_ping_records_install_and_offers_update(self):
        AppRelease.objects.create(platform='android', version='1.2.0', min_version='1.0.5', url='https://x.test/a.apk')
        r = self.client.post('/api/v1/app/ping/', {'platform': 'android', 'version': '1.0.0'},
                             content_type='application/json', **self.H(self.gen))
        j = r.json()
        self.assertTrue(j['update'] and j['required'])
        self.assertEqual(j['latest'], '1.2.0')
        self.assertEqual(AppInstall.objects.get(user=self.gen).app_version, '1.0.0')
        r = self.client.post('/api/v1/app/ping/', {'platform': 'android', 'version': '1.2.0'},
                             content_type='application/json', **self.H(self.gen))
        self.assertFalse(r.json()['update'])
        self.assertEqual(AppInstall.objects.filter(user=self.gen).count(), 1)

    def test_staff_ping_is_recorded_but_not_counted_as_member_adoption(self):
        self.client.post('/api/v1/app/ping/', {'platform': 'android', 'version': '1.0.0'},
                         content_type='application/json', **self.H(self.dev))
        self.assertEqual(AppInstall.objects.filter(user=self.dev).count(), 1)
        self.assertEqual(adoption.stats()['installed'], 0)

    def test_web_app_ping_counts_web_install(self):
        self.client.force_login(self.gen)
        self.assertEqual(self.client.post('/app/ping/').status_code, 200)
        self.assertTrue(AppInstall.objects.filter(user=self.gen, platform='web').exists())

    # ---------------------------------------------------------------- errors: grouped, linked, severe only
    def _fail(self, exc, path='/boom/'):
        req = RequestFactory().get(path)
        req.user = self.gen
        ErrorTrackingMiddleware(lambda r: None).process_exception(req, exc)

    def test_same_error_is_one_row_one_alert_linked_to_it(self):
        for _ in range(7):
            self._fail(ValueError('bad'))
        e = ErrorEvent.objects.get()
        self.assertEqual(e.count, 7)
        n = Notification.objects.filter(user=self.adm)
        self.assertEqual(n.count(), 1)  # not 7
        self.assertEqual(n[0].url, f'/console/errors/{e.pk}/')
        self.assertEqual(Notification.objects.filter(user=self.dev).count(), 1)  # developers too
        self.assertEqual(len(mail.outbox), 0)  # a normal error is not e-mailed

    def test_repeat_milestone_and_comeback_alert(self):
        for _ in range(10):
            self._fail(ValueError('bad'))
        self.assertEqual(Notification.objects.filter(user=self.adm).count(), 2)  # new + "repeating 10"
        ErrorEvent.objects.update(status='resolved')
        self._fail(ValueError('bad'))
        self.assertTrue(Notification.objects.filter(user=self.adm, title='An error came back').exists())

    def test_critical_error_emails_developers(self):
        from django.db import OperationalError

        self._fail(OperationalError('db down'))
        e = ErrorEvent.objects.get()
        self.assertEqual(e.severity, 'critical')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('dev@x.com', mail.outbox[0].to)

    def test_error_detail_page_and_api(self):
        e = ErrorEvent.objects.create(path='/p/', kind='KeyError', message='m', trace='t')
        self.client.force_login(self.adm)
        self.assertContains(self.client.get(f'/console/errors/{e.pk}/'), 'KeyError')
        self.client.post(f'/console/errors/{e.pk}/')
        e.refresh_from_db()
        self.assertEqual(e.status, 'resolved')
        self.client.force_login(self.gen)
        self.assertEqual(self.client.get(f'/console/errors/{e.pk}/').status_code, 403)
        r = self.client.get(f'/api/v1/staff/errors/?id={e.pk}', **self.H(self.adm))
        self.assertEqual([i['id'] for i in r.json()['items']], [e.pk])

    # ---------------------------------------------------------------- inbox
    def test_inbox_filters_and_new_member_and_report_alerts(self):
        self._fail(ValueError('x'))
        with self.captureOnCommitCallbacks(execute=True):
            newbie = mk('new@x.com', 'buyer')
            post = Post.objects.create(author=self.gen, caption='c')
            Report.objects.create(reporter=newbie, post=post, reason='spam')
        self.client.force_login(self.adm)
        kinds = {n.title for n in Notification.objects.filter(user=self.adm)}
        self.assertTrue({'New member', 'Community report', 'New error on the site'} <= kinds)
        r = self.client.get('/notifications/?f=error')
        self.assertEqual([n.title for n in r.context['items']], ['New error on the site'])
        self.assertEqual(self.client.get('/notifications/?f=signup').context['items'][0].title, 'New member')
        self.assertEqual(self.client.get('/notifications/?f=report').context['items'][0].title, 'Community report')
        self.assertContains(self.client.get('/notifications/'), 'Mark all read')
        self.client.post('/notifications/', {'next': '/notifications/?f=error'})
        self.assertEqual(Notification.objects.filter(user=self.adm, read=False).count(), 0)
        for n in self.client.get('/api/v1/notifications/', **self.H(self.adm)).json()['items']:
            self.assertIn(n['kind'], ('error', 'report', 'signup'))

    # ---------------------------------------------------------------- adoption report + reminders
    def test_stats_and_member_list_column(self):
        AppInstall.objects.create(user=self.gen, platform='android', app_version='1.0.0')
        st = adoption.stats()
        self.assertEqual((st['members'], st['installed'], st['android'], st['not_installed']), (2, 1, 1, 1))
        self.client.force_login(self.adm)
        self.assertContains(self.client.get('/console/users/'), 'Android 1.0.0')
        r = self.client.get('/console/users/?app=no')
        self.assertEqual([u.email for u in r.context['users'] if u.role in adoption.MEMBER_ROLES], ['col@x.com'])
        self.assertContains(self.client.get('/console/analytics/'), 'Installed the app')
        j = self.client.get('/api/v1/staff/adoption/', **self.H(self.adm)).json()
        self.assertEqual(j['installed'], 1)

    def test_reminders_are_capped_and_skip_users_who_are_done(self):
        old = timezone.now() - timedelta(days=5)
        User.objects.update(date_joined=old)
        AppInstall.objects.create(user=self.col, platform='android', app_version='1.0.0')
        sent = adoption.send_reminders()
        self.assertEqual(sent, {'install': 1, 'scan': 1})  # gen: install, col: first scan
        self.assertEqual(adoption.send_reminders(), {'install': 0, 'scan': 0})  # not again this week
        AdoptionReminder.objects.update(created=timezone.now() - timedelta(days=9))
        self.assertEqual(sum(adoption.send_reminders().values()), 2)
        AdoptionReminder.objects.update(created=timezone.now() - timedelta(days=9))
        self.assertEqual(sum(adoption.send_reminders().values()), 2)
        AdoptionReminder.objects.update(created=timezone.now() - timedelta(days=9))
        self.assertEqual(sum(adoption.send_reminders().values()), 0)  # three is the limit

    @override_settings(CRON_SECRET='s3cret')
    def test_cron_needs_the_secret(self):
        User.objects.update(date_joined=timezone.now() - timedelta(days=5))
        self.assertEqual(self.client.get('/cron/reminders/').status_code, 403)
        self.assertEqual(self.client.get('/cron/reminders/', HTTP_AUTHORIZATION='Bearer wrong').status_code, 403)
        r = self.client.get('/cron/reminders/', HTTP_AUTHORIZATION='Bearer s3cret')
        self.assertEqual(r.json(), {'install': 2, 'scan': 0})

    def test_only_admin_can_send_reminders_from_analytics(self):
        an = mk('an@x.com', 'analyst')
        self.client.force_login(an)
        self.assertEqual(self.client.post('/console/analytics/', {'remind': '1'}).status_code, 403)

    # ---------------------------------------------------------------- landing
    @override_settings(APP_DOWNLOAD_URL='https://x.test/CircularAI.apk')
    def test_landing_has_one_call_to_action_and_qr(self):
        r = self.client.get('/')
        html = r.content.decode()
        self.assertEqual(html.count('Get started free'), 1)
        self.assertNotIn('Create account', html)
        self.assertIn('Already have an account?', html)
        self.assertIn('/app/qr.svg', html)
        self.assertEqual(self.client.get('/app/qr.svg')['Content-Type'], 'image/svg+xml')
        self.client.force_login(self.gen)
        html = self.client.get('/').content.decode()
        self.assertIn('Open app', html)
        self.assertNotIn('Get started free', html)

    def test_no_qr_without_a_download_link(self):
        self.assertEqual(self.client.get('/app/qr.svg').status_code, 404)
        self.assertContains(self.client.get('/'), 'caInstallBtn')  # the install button is always there

    def test_footer_cta_not_duplicated_elsewhere(self):
        html = self.client.get('/how-it-works/').content.decode()
        self.assertEqual(html.count('Get started free'), 1)
        self.client.force_login(self.gen)
        self.assertContains(self.client.get('/how-it-works/'), 'Open app')


class AppUsersPageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = mk('adm@x.com', 'admin')
        self.gen, self.col = mk('gen@x.com', 'generator'), mk('col@x.com', 'collector')

    def test_page_shows_online_and_outdated(self):
        self.client.force_login(self.adm)
        from datetime import timedelta

        from django.utils import timezone

        from apps.api.models import AppInstall, AppRelease

        AppRelease.objects.update_or_create(platform='android', defaults={'version': '1.2.0', 'url': 'https://x.test/a.apk'})
        AppInstall.objects.create(user=self.gen, platform='android', app_version='1.0.0')
        old = AppInstall.objects.create(user=self.col, platform='android', app_version='1.2.0')
        AppInstall.objects.filter(pk=old.pk).update(last_seen=timezone.now() - timedelta(days=9))
        from apps.core import adoption

        s, rows = adoption.app_users()
        self.assertEqual((s['installs'], s['online'], s['outdated'], s['idle']), (2, 1, 1, 1))
        self.assertEqual([r['outdated'] for r in rows if r['user'] == self.gen], [True])
        r = self.client.get('/console/app-users/?outdated=yes')
        self.assertContains(r, 'Update to 1.2.0')
        self.assertEqual(self.client.get('/export/appusers/?fmt=xlsx').status_code, 200)
