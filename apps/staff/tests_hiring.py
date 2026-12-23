import io

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings

from apps.core.tests import Base
from . import cvcheck
from .models import Application, JobPosting

GOOD = """John Mwangi
john.mwangi@example.com  0712 345 678
Profile
Support agent with three years of customer support experience in Kirinyaga.
Education
Diploma in Information Technology, Kirinyaga University, 2019 - 2022
Work experience
Customer support agent, Nairobi Tech Ltd, 2022 - 2025. Handled tickets, phone support and email support for over 400 customers,
trained new agents and wrote help articles. Used ticketing tools, Excel and CRM software every day.
Skills
Customer support, communication, ticketing, troubleshooting, Excel, teamwork, Swahili and English
References available on request.
"""


def pdf_bytes(text):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.splitlines():
        c.drawString(40, y, line[:110])
        y -= 14
    c.save()
    return buf.getvalue()


def docx_bytes(text):
    from docx import Document

    d = Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


class HiringTests(Base):
    def setUp(self):
        super().setUp()
        self.job = JobPosting.objects.create(
            title='Support Agent', role='support', description='Help members by phone and email.',
            requirements='Customer support, communication, ticketing, troubleshooting, Excel',
        )

    def apply(self, name='John Mwangi', email='john@example.com', data=GOOD, fname='cv.pdf', **extra):
        body = pdf_bytes(data) if fname.endswith('.pdf') else docx_bytes(data) if fname.endswith('.docx') else data.encode()
        post = {
            'name': name, 'email': email, 'phone': '0712345678', 'education': 'diploma', 'years_experience': 3,
            'skills': 'support', 'cover_letter': 'I love this work.', 'cv_file': SimpleUploadedFile(fname, body), **extra,
        }
        return Client().post(f'/careers/{self.job.pk}/', post)

    def test_pdf_and_docx_are_read(self):
        for fn in ('cv.pdf', 'cv.docx'):
            up = SimpleUploadedFile(fn, pdf_bytes(GOOD) if fn.endswith('pdf') else docx_bytes(GOOD))
            text, problem = cvcheck.extract_text(up)
            self.assertEqual(problem, '')
            self.assertIn('Diploma', text)

    def test_fake_files_and_non_cvs_are_caught(self):
        _, problem = cvcheck.extract_text(SimpleUploadedFile('x.pdf', b'not a pdf at all'))
        self.assertIn('not a real PDF', problem)
        _, problem = cvcheck.extract_text(SimpleUploadedFile('x.exe', b'MZ'))
        self.assertTrue(problem)
        rep = cvcheck.analyse('Buy cheap watches now! Click here for a prize. ' * 8, name='John Mwangi', job=self.job)
        self.assertEqual(rep['verdict'], 'invalid')

    def test_good_cv_scores_valid_and_is_shortlisted_by_email(self):
        mail.outbox.clear()
        r = self.apply()
        a = Application.objects.get(email='john@example.com')
        self.assertRedirects(r, f'/careers/status/{a.token}/')
        self.assertEqual(a.ai_verdict, 'valid', a.ai_report)
        self.assertGreaterEqual(a.ai_score, 75)
        self.assertEqual(a.status, 'shortlisted')
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(any('received' in s for s in subjects), subjects)
        self.assertTrue(any('shortlisted' in s.lower() for s in subjects), subjects)
        self.assertTrue(a.cv_file)

    def test_wrong_name_and_garbage_are_flagged(self):
        self.apply(name='Peter Otieno', email='p@example.com')
        a = Application.objects.get(email='p@example.com')
        self.assertNotEqual(a.ai_verdict, 'valid')
        self.assertTrue(any('name' in f for f in a.ai_report['flags']))
        mail.outbox.clear()
        self.apply(email='junk@example.com', data='hello ' * 10)
        j = Application.objects.get(email='junk@example.com')
        self.assertEqual(j.ai_verdict, 'invalid')
        self.assertTrue(any('valid CV' in m.subject for m in mail.outbox))
        self.assertEqual(j.status, 'new')

    def test_same_cv_from_another_email_is_flagged(self):
        self.apply()
        self.apply(email='copy@example.com')
        self.assertTrue(any('already' in f for f in Application.objects.get(email='copy@example.com').ai_report['flags']))

    def test_hr_review_and_status_emails(self):
        self.apply(name='Peter Otieno', email='p@example.com')
        a = Application.objects.get(email='p@example.com')
        hr = self.login(self.adm)
        self.assertEqual(hr.get('/hr/applications/').status_code, 200)
        self.assertEqual(hr.get(f'/hr/applications/{a.pk}/').status_code, 200)
        self.assertEqual(hr.get(f'/hr/applications/{a.pk}/cv/').status_code, 200)
        mail.outbox.clear()
        hr.post('/hr/applications/', {'id': a.pk, 'action': 'interview', 'interview_at': '2027-01-12T10:00', 'interview_where': 'Kerugoya office'})
        a.refresh_from_db()
        self.assertEqual(a.status, 'interview')
        body = mail.outbox[-1].body
        self.assertIn('12 January 2027 at 10:00', body)
        self.assertIn('Kerugoya office', body)
        self.assertIn(f'/careers/status/{a.token}/', body)
        self.assertEqual(Client().get(f'/careers/status/{a.token}/').status_code, 200)

    def test_only_hr_sees_applications_and_cvs(self):
        self.apply()
        a = Application.objects.get()
        b = self.login(self.buy)
        self.assertEqual(b.get(f'/hr/applications/{a.pk}/').status_code, 403)
        self.assertEqual(b.get(f'/hr/applications/{a.pk}/cv/').status_code, 403)

    def test_applicant_can_replace_cv(self):
        self.apply(email='junk@example.com', data='hello ' * 10)
        a = Application.objects.get(email='junk@example.com')
        r = Client().post(f'/careers/status/{a.token}/', {'cv_file': SimpleUploadedFile('new.pdf', pdf_bytes(GOOD))})
        self.assertEqual(r.status_code, 302)
        a.refresh_from_db()
        self.assertEqual(a.ai_verdict, 'valid', a.ai_report)


class AssistantTests(Base):
    def test_assistant_is_on_website_pages_with_faq_data(self):
        for url in ('/', '/careers/', '/help/'):
            r = Client().get(url)
            self.assertContains(r, 'CircuraAI Assistant')
            self.assertContains(r, 'caAsstData')
        r = self.login(self.adm).get('/')
        self.assertContains(r, '"auth": true')
