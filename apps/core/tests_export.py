from django.core import signing
from django.test import Client

from apps.core.export_views import SALT
from apps.core.report_data import REPORTS
from apps.core.tests import Base


class ExportTests(Base):
    def test_every_report_every_format(self):
        c = self.login(self.adm)
        for key in REPORTS:
            for fmt, magic in (('xlsx', b'PK'), ('pdf', b'%PDF'), ('csv', b'\xef\xbb\xbf')):
                r = c.get(f'/export/{key}/?fmt={fmt}')
                self.assertEqual(r.status_code, 200, (key, fmt))
                self.assertTrue(r.content.startswith(magic), (key, fmt))
                self.assertIn('CircularAI-', r['Content-Disposition'])

    def test_roles_and_login(self):
        self.assertIn(Client().get('/export/ledger/').status_code, (302, 403))
        self.assertEqual(self.login(self.buy).get('/export/ledger/').status_code, 403)

    def test_signed_link(self):
        t = signing.dumps({'u': self.adm.pk, 'k': 'members', 'f': 'csv'}, salt=SALT)
        self.assertEqual(Client().get(f'/export/dl/{t}/').status_code, 200)
        self.assertEqual(Client().get('/export/dl/bad/').status_code, 410)


class PagingAndAppExportTests(Base):
    def test_pager_helper(self):
        from django.test import RequestFactory

        from apps.core.paging import paginate

        req = RequestFactory().get('/x/?q=a&rp=3')
        pg = paginate(req, list(range(100)), 8, 'rp')
        self.assertEqual((pg.number, len(pg), pg.qs), (3, 8, 'q=a'))
        self.assertIn(None, pg.window)
        bad = paginate(RequestFactory().get('/x/?rp=999'), list(range(20)), 8, 'rp')
        self.assertEqual(bad.number, 3)
        self.assertEqual(paginate(RequestFactory().get('/x/?rp=abc'), [1], 8, 'rp').number, 1)

    def test_pages_render_with_pager(self):
        c = self.login(self.adm)
        for url in ('/console/mining/', '/console/users/', '/console/errors/', '/console/payments/', '/notifications/', '/console/users/?page=99'):
            self.assertEqual(c.get(url).status_code, 200, url)

    def test_app_link_and_paging(self):
        from apps.api.tests import API, ApiBase

        class T(ApiBase):
            pass

        t = T('run')
        t.adm = self.adm
        from apps.api.models import ApiToken

        tok = ApiToken.issue(self.adm)
        r = t.call(tok, 'get', 'staff/users/?per=5&page=1').json()
        self.assertEqual(len(r['items']), min(5, r['total']))
        self.assertIn('has_more', r)
        r = t.call(tok, 'post', 'staff/export-link/', {'key': 'ledger', 'fmt': 'pdf'})
        self.assertEqual(r.status_code, 200, r.content)
        url = r.json()['url']
        self.assertEqual(Client().get(url[url.index('/export/'):]).status_code, 200)
        self.assertEqual(t.call(tok, 'post', 'staff/export-link/', {'key': 'nope'}).status_code, 404)
