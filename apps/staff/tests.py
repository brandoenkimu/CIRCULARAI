"""Staff portal, payroll, hiring, privacy rights and the access rules around them."""

import json
import re
from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client
from apps.core.models import SurveyResponse
from apps.core.tests import Base
from .models import Application, Attendance, JobPosting, Payslip, StaffProfile

U = get_user_model()
MONTH = date(2026, 11, 1)


class StaffBase(Base):
    def setUp(self):
        super().setUp()
        self.hr = U.objects.create_user(
            'hr@circularai.app', 'demo1234', name='Hana HR', role='hr', email_verified=True
        )
        self.dev = U.objects.create_user(
            'dev@circularai.app', 'demo1234', name='Dan Dev', role='developer', email_verified=True
        )
        self.analyst = U.objects.create_user(
            'an@circularai.app', 'demo1234', name='Ann Analyst', role='analyst', email_verified=True
        )
        for u, salary in ((self.hr, 90000), (self.dev, 120000), (self.analyst, 80000)):
            StaffProfile.objects.create(
                user=u, job_title=u.get_role_display(), monthly_salary=salary
            )

    def make_slip(self, user, status='draft'):
        return Payslip.objects.create(
            user=user, period=MONTH, basic=Decimal('100000'), paye=Decimal('15000'), status=status
        )


class PortalTests(StaffBase):
    def test_every_staff_role_opens_the_portal_customers_do_not(self):
        for u in (self.hr, self.dev, self.analyst, self.sup, self.adm):
            self.assertEqual(self.login(u).get('/staff/').status_code, 200, u.role)
        self.assertEqual(self.login(self.gen).get('/staff/').status_code, 403)

    def test_clock_in_and_out_once_a_day(self):
        c = self.login(self.dev)
        c.post('/staff/clock/')
        self.assertIsNone(Attendance.objects.get(user=self.dev).clock_out)
        c.post('/staff/clock/')
        self.assertIsNotNone(Attendance.objects.get(user=self.dev).clock_out)
        c.post('/staff/clock/')
        self.assertEqual(Attendance.objects.filter(user=self.dev).count(), 1)
        self.assertEqual(self.login(self.gen).post('/staff/clock/').status_code, 403)

    def test_role_tools_are_limited_to_the_role(self):
        dev, analyst = self.login(self.dev), self.login(self.analyst)
        self.assertEqual(dev.get('/console/errors/').status_code, 200)
        self.assertEqual(dev.get('/console/analytics/').status_code, 403)
        self.assertEqual(dev.get('/console/users/').status_code, 403)
        self.assertEqual(dev.get('/console/audit/').status_code, 403)
        self.assertEqual(analyst.get('/console/analytics/').status_code, 200)
        self.assertEqual(analyst.get('/console/model-eval/').status_code, 200)
        self.assertEqual(analyst.get('/console/surveys/').status_code, 200)
        self.assertEqual(analyst.get('/console/errors/').status_code, 403)
        self.assertEqual(analyst.get('/console/payments/').status_code, 403)
        self.assertEqual(self.login(self.gen).get('/console/model-eval/').status_code, 403)


class PayslipSecurityTests(StaffBase):
    def test_payslip_visibility(self):
        draft, approved = self.make_slip(self.dev), None
        owner, other = self.login(self.dev), self.login(self.analyst)
        self.assertEqual(
            owner.get(f'/staff/payslips/{draft.pk}/').status_code, 403
        )  # drafts are HR-only
        draft.status = 'approved'
        draft.save()
        self.assertEqual(owner.get(f'/staff/payslips/{draft.pk}/').status_code, 200)
        self.assertEqual(
            other.get(f'/staff/payslips/{draft.pk}/').status_code, 403
        )  # not a colleague's
        self.assertEqual(self.login(self.gen).get(f'/staff/payslips/{draft.pk}/').status_code, 403)
        self.assertEqual(self.login(self.hr).get(f'/staff/payslips/{draft.pk}/').status_code, 200)
        self.assertEqual(Client().get(f'/staff/payslips/{draft.pk}/').status_code, 302)

    def test_hr_pages_are_closed_to_everyone_else(self):
        slip = self.make_slip(self.dev)
        for url in (
            '/hr/staff/',
            '/hr/attendance/',
            '/hr/payroll/',
            f'/hr/payroll/{slip.pk}/',
            '/hr/jobs/',
            '/hr/applications/',
        ):
            for who in (self.dev, self.gen, self.sup):
                self.assertEqual(self.login(who).get(url).status_code, 403, f'{who.role} {url}')
            self.assertEqual(Client().get(url).status_code, 302)
            self.assertEqual(self.login(self.hr).get(url).status_code, 200, url)

    def test_payroll_lifecycle_and_locking(self):
        hr = self.login(self.hr)
        hr.post('/hr/payroll/', {'generate': '1', 'month': '2026-11'})
        slip = Payslip.objects.get(user=self.dev, period=MONTH)
        self.assertEqual(slip.basic, Decimal('120000'))
        hr.post(
            f'/hr/payroll/{slip.pk}/',
            {
                'basic': '120000',
                'allowances': '5000',
                'paye': '20000',
                'nssf': '2160',
                'shif': '3300',
                'housing_levy': '1800',
                'other_deductions': '0',
                'notes': '',
            },
        )
        slip.refresh_from_db()
        self.assertEqual(slip.net, Decimal('97740'))
        hr.post(
            f'/hr/payroll/{slip.pk}/', {'action': 'pay', 'reference': 'ABC123XYZ'}
        )  # cannot pay before approval
        self.assertEqual(Payslip.objects.get(pk=slip.pk).status, 'draft')
        hr.post(f'/hr/payroll/{slip.pk}/', {'action': 'approve'})
        hr.post(
            f'/hr/payroll/{slip.pk}/', {'action': 'pay', 'reference': 'x'}
        )  # reference too short
        self.assertEqual(Payslip.objects.get(pk=slip.pk).status, 'approved')
        hr.post(f'/hr/payroll/{slip.pk}/', {'action': 'pay', 'reference': 'QWE45RTY67'})
        slip.refresh_from_db()
        self.assertEqual((slip.status, slip.reference), ('paid', 'QWE45RTY67'))
        hr.post(
            f'/hr/payroll/{slip.pk}/',
            {
                'basic': '1',
                'allowances': '0',
                'paye': '0',
                'nssf': '0',
                'shif': '0',
                'housing_levy': '0',
                'other_deductions': '0',
                'notes': 'tamper',
            },
        )
        self.assertEqual(
            Payslip.objects.get(pk=slip.pk).basic, Decimal('120000')
        )  # paid slips are locked

    def test_hr_cannot_approve_or_edit_own_pay(self):
        mine = self.make_slip(self.hr)
        hr = self.login(self.hr)
        self.assertEqual(hr.post(f'/hr/payroll/{mine.pk}/', {'action': 'approve'}).status_code, 403)
        self.assertEqual(Payslip.objects.get(pk=mine.pk).status, 'draft')
        own_profile = self.hr.staff_profile
        self.assertEqual(hr.get(f'/hr/staff/{own_profile.pk}/').status_code, 403)
        self.assertEqual(self.login(self.adm).get(f'/hr/staff/{own_profile.pk}/').status_code, 200)

    def test_negative_amounts_rejected(self):
        slip = self.make_slip(self.dev)
        self.login(self.hr).post(
            f'/hr/payroll/{slip.pk}/',
            {
                'basic': '-5',
                'allowances': '0',
                'paye': '0',
                'nssf': '0',
                'shif': '0',
                'housing_levy': '0',
                'other_deductions': '0',
                'notes': '',
            },
        )
        self.assertEqual(Payslip.objects.get(pk=slip.pk).basic, Decimal('100000'))


class HiringTests(StaffBase):
    def setUp(self):
        super().setUp()
        self.job = JobPosting.objects.create(
            title='Support agent', role='support', description='Help users'
        )

    def apply(self, client=None, **extra):
        data = {
            'name': 'Joy',
            'email': 'joy@example.com',
            'phone': '0712345678',
            'cover_letter': 'I would love to help.',
            'cv_link': 'https://example.com/joy-cv.pdf',
            **extra,
        }
        return (client or Client()).post(f'/careers/{self.job.pk}/', data)

    def test_public_can_browse_and_apply_once(self):
        self.assertContains(Client().get('/careers/'), 'Support agent')
        self.assertEqual(self.apply().status_code, 302)
        self.apply()
        self.assertEqual(Application.objects.filter(email='joy@example.com').count(), 1)

    def test_honeypot_and_bad_link_rejected(self):
        self.apply(website='http://spam')
        self.apply(email='b@example.com', cv_link='javascript:alert(1)')
        self.assertEqual(Application.objects.count(), 0)

    def test_closed_job_not_applicable(self):
        self.job.status = 'closed'
        self.job.save()
        self.assertEqual(Client().get(f'/careers/{self.job.pk}/').status_code, 404)

    def test_hire_creates_staff_account_with_invitation(self):
        self.apply()
        app = Application.objects.get()
        self.login(self.hr).post('/hr/applications/', {'id': app.pk, 'action': 'hire'})
        user = U.objects.get(email='joy@example.com')
        self.assertEqual(user.role, 'support')
        self.assertFalse(user.has_usable_password())
        self.assertTrue(StaffProfile.objects.filter(user=user).exists())
        link = re.search(r'/reset/[\w-]+/[\w-]+/', mail.outbox[-1].body).group(0)
        Client().post(link, {'password': 'Joyful#Pass2026', 'confirm': 'Joyful#Pass2026'})
        self.assertTrue(U.objects.get(pk=user.pk).check_password('Joyful#Pass2026'))

    def test_hr_cannot_create_admin_accounts(self):
        self.login(self.hr).post(
            '/hr/staff/',
            {'name': 'Evil', 'email': 'evil@example.com', 'role': 'admin', 'monthly_salary': '1'},
        )
        self.assertFalse(U.objects.filter(email='evil@example.com').exists())
        self.login(self.hr).post(
            '/hr/staff/',
            {
                'name': 'Mia',
                'email': 'mia@example.com',
                'role': 'analyst',
                'monthly_salary': '70000',
            },
        )
        self.assertEqual(U.objects.get(email='mia@example.com').role, 'analyst')

    def test_signup_cannot_pick_a_staff_role(self):
        r = Client().post(
            '/signup/',
            {
                'name': 'Mallory',
                'email': 'm@example.com',
                'role': 'admin',
                'password': 'Sup3r#Secret1',
                'confirm': 'Sup3r#Secret1',
                'terms': 'on',
            },
        )
        self.assertFalse(U.objects.filter(email='m@example.com').exists())


class PrivacyAndPublicTests(StaffBase):
    def test_export_contains_only_own_data(self):
        data = json.loads(self.login(self.gen).get('/account/data/').content)
        self.assertEqual(data['profile']['email'], self.gen.email)
        self.assertNotIn(self.gen2.email, json.dumps(data))
        self.assertEqual(Client().get('/account/data/').status_code, 302)

    def test_delete_account_anonymises_and_blocks_login(self):
        c = self.login(self.gen2)
        self.assertContains(c.post('/account/delete/', {'password': 'wrong'}), 'Wrong password')
        c.post('/account/delete/', {'password': 'demo1234'})
        user = U.objects.get(pk=self.gen2.pk)
        self.assertFalse(user.is_active)
        self.assertEqual(user.name, 'Deleted user')
        self.assertTrue(user.email.endswith('@deleted.invalid'))
        self.assertEqual(
            self.login(self.sup).post('/account/delete/', {'password': 'demo1234'}).status_code, 302
        )
        self.assertTrue(U.objects.get(pk=self.sup.pk).is_active)  # staff cannot delete themselves

    def test_surveys(self):
        c = self.login(self.gen)
        answers = {f'q{i}': 5 if i % 2 else 1 for i in range(1, 11)}
        c.post('/survey/sus/', answers)
        self.assertEqual(SurveyResponse.objects.get(kind='sus').score, 100.0)
        self.assertEqual(Client().get('/survey/sus/').status_code, 302)  # SUS needs sign-in
        self.assertEqual(Client().get('/survey/req/').status_code, 200)  # requirements is public
        Client().post(
            '/survey/req/',
            {
                'role': 'collector',
                'problem': ['price'],
                'features': ['scan'],
                'smartphone': 'yes',
                'would_pay': 'yes',
            },
        )
        Client().post('/survey/sus/', {**answers, 'q1': 9})  # out of range is refused
        self.assertEqual(SurveyResponse.objects.count(), 2)
        self.assertEqual(self.login(self.analyst).get('/console/surveys/?csv=sus').status_code, 200)
        self.assertEqual(c.get('/console/surveys/').status_code, 403)

    def test_public_pages_and_certificate(self):
        for url in ('/impact/', '/help/', '/privacy/', '/terms/', '/careers/'):
            self.assertEqual(Client().get(url).status_code, 200, url)
        page = self.login(self.gen).get('/certificate/')
        token = page.context['token']
        self.assertEqual(Client().get(f'/certificate/{token}/').status_code, 200)
        self.assertEqual(Client().get(f'/certificate/{token}x/').status_code, 404)

    def test_receipt_access(self):
        from apps.marketplace.models import Order
        from apps.payments.models import Payment

        order = Order.objects.filter(buyer=self.buy).first() or Order.objects.first()
        pay = Payment.objects.create(
            order=order, phone='254700000001', amount=500, status='success', receipt='QK12345'
        )
        self.assertEqual(
            self.login(order.buyer).get(f'/payments/receipt/{pay.pk}/').status_code, 200
        )
        self.assertEqual(self.login(self.col).get(f'/payments/receipt/{pay.pk}/').status_code, 403)
        pay.status = 'failed'
        pay.save()
        self.assertEqual(
            self.login(order.buyer).get(f'/payments/receipt/{pay.pk}/').status_code, 404
        )

    def test_service_worker_never_caches_private_pages(self):
        body = Client().get('/sw.js').content.decode()
        for private in ('hr', 'staff', 'wallet', 'chat', 'account', 'payments'):
            self.assertIn(private, body.split('NEVER =')[1].split(';')[0])
