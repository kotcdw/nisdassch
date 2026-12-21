"""Intelligent & Analytics Dashboard: real figures, filters, role access and exports."""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestBase
from billing.models import Payment, FeeDiscount, InvoiceLine, apply_discounts_to_invoice
from enquiries.models import Enquiry
from finance.models import Income, IncomeType
from hr.models import Department, StaffProfile
from news.models import Announcement

URL = '/api/v1/analytics/dashboard/'
TODAY = date(2026, 11, 18)   # a Wednesday inside the test term


def at(d, h=10):
    return timezone.make_aware(timezone.datetime(d.year, d.month, d.day, h, 0))


@mock.patch('django.utils.timezone.localdate', return_value=TODAY)
class DashboardTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.head = User.objects.create_user(email='head@test.edu.gh', password='pass12345', full_name='Head', role='head')
        self.bursar = User.objects.create_user(email='bursar@test.edu.gh', password='pass12345', full_name='Bursar', role='bursar')
        Payment.objects.create(invoice=self.invoice, amount=Decimal('300'), method='momo', status='completed', paid_at=at(TODAY))
        Payment.objects.create(invoice=self.invoice, amount=Decimal('200'), method='cash', status='completed', paid_at=at(TODAY - timedelta(days=40)))
        Payment.objects.create(invoice=self.invoice, amount=Decimal('999'), method='cash', status='pending', paid_at=at(TODAY))
        self.invoice.recompute_totals(); self.invoice.save()
        Income.objects.create(income_type=IncomeType.objects.create(name='Uniform sales'), amount=Decimal('50'), date=TODAY)
        Announcement.objects.create(title='PTA meeting', body='x', status='published', visibility='parents', category='pta', published_at=at(TODAY))
        Announcement.objects.create(title='Staff briefing', body='x', status='published', visibility='staff', published_at=at(TODAY - timedelta(days=1)))
        Announcement.objects.create(title='Draft', body='x', status='draft')
        Enquiry.objects.create(student_name='Kofi', parent_name='Ama', phone='0244', source='WhatsApp', status='new')
        Enquiry.objects.create(student_name='Esi', parent_name='Yaa', phone='0245', source='Walk-in', status='enrolled')
        Enquiry.objects.update(created_at=at(TODAY))
        dept = Department.objects.create(name='Mathematics')
        StaffProfile.objects.create(user=self.teacher, department=dept, job_title='Maths teacher', status='active')
        StaffProfile.objects.create(user=self.bursar, status='exited')

    def get(self, section, **params):
        return self.client.get(f'{URL}{section}/', params)

    def test_meta_lists_only_dashboards_the_role_may_open(self, _m):
        self.auth(self.head)
        keys = [s['key'] for s in self.client.get(URL).data['sections']]
        self.assertEqual(keys, ['overview', 'settings', 'students', 'fees', 'bills', 'notices', 'income', 'enquiries', 'staff'])
        self.auth(self.bursar)
        keys = [s['key'] for s in self.client.get(URL).data['sections']]
        self.assertIn('fees', keys); self.assertIn('income', keys)
        self.assertNotIn('staff', keys); self.assertNotIn('enquiries', keys)
        self.assertEqual(self.get('staff').status_code, 403)
        self.assertEqual(self.get('enquiries').status_code, 403)
        # teachers and parents have no Analytics module at all
        for u in (self.teacher, self.parent):
            self.auth(u)
            self.assertEqual(self.client.get(URL).status_code, 403)
            self.assertEqual(self.get('students').status_code, 403)
        self.auth(self.head)
        self.assertEqual(self.get('nonsense').status_code, 404)

    def test_fee_figures_come_from_completed_payments(self, _m):
        self.auth(self.head)
        r = self.get('fees', period='week')
        self.assertEqual(r.status_code, 200)
        k = {x['key']: x['value'] for x in r.data['kpis']}
        self.assertEqual(k['billed'], 1000.0)
        self.assertEqual(k['collected'], 500.0)       # pending payment not counted
        self.assertEqual(k['outstanding'], 500.0)
        self.assertEqual(r.data['per']['day'], 300.0)
        self.assertEqual(r.data['per']['term'], 500.0)
        self.assertEqual(sum(p['value'] for p in r.data['series']), 300.0)   # this week only
        self.assertEqual(len(r.data['series']), 7)
        self.assertEqual(r.data['collection_rate'], 50)
        r7 = self.get('fees', range='7d')
        self.assertEqual({m['key']: m['value'] for m in r7.data['methods']}, {'momo': 300.0})
        self.assertEqual(len(self.get('fees', period='day').data['series']), 8)
        self.assertEqual(sum(p['value'] for p in self.get('fees', period='term').data['series']), 500.0)

    def test_income_notices_enquiries_staff(self, _m):
        self.auth(self.head)
        inc = {x['key']: x['value'] for x in self.get('income').data['kpis']}
        self.assertEqual(inc['today'], 350.0)          # 300 fees + 50 uniform
        self.assertEqual(inc['term'], 550.0)
        types = {t['name']: t['value'] for t in self.get('income').data['types']}
        self.assertEqual(types, {'School fees': 500.0, 'Uniform sales': 50.0})

        n = self.get('notices', range='7d').data
        nk = {x['key']: x['value'] for x in n['kpis']}
        self.assertEqual((nk['total'], nk['students'], nk['staff']), (2, 1, 1))
        self.assertEqual(len(n['recent']), 2)          # drafts never shown

        e = self.get('enquiries').data
        ek = {x['key']: x['value'] for x in e['kpis']}
        self.assertEqual((ek['waiting'], ek['conversion']), (1, 50))

        s = self.get('staff').data
        sk = {x['key']: x['value'] for x in s['kpis']}
        self.assertEqual((sk['active'], sk['stopped']), (3, 1))   # admin, teacher, head active; bursar exited
        self.assertIn({'name': 'Mathematics', 'value': 1}, s['departments'])

    def test_students_settings_bills_and_overview(self, _m):
        FeeDiscount.objects.create(student=self.student, term=self.term, name='Academic excellence', kind='percent', value=Decimal('10'))
        apply_discounts_to_invoice(self.invoice)
        self.auth(self.head)
        st = self.get('students').data
        self.assertEqual(st['kpis'][0]['value'], 1)
        self.assertEqual(st['gender'], [{'name': 'Girls', 'value': 1}, {'name': 'Boys', 'value': 0}])
        b = {x['key']: x['value'] for x in self.get('bills').data['kpis']}
        self.assertEqual((b['billed'], b['awards'], b['value']), (1000.0, 1, 100.0))
        f = {x['key']: x['value'] for x in self.get('fees').data['kpis']}
        self.assertEqual((f['billed'], f['outstanding']), (900.0, 400.0))
        st = self.get('settings').data
        self.assertTrue(any(i['label'] == 'Current term' and i['done'] for g in st['checklist'] for i in g['items']))
        ov = self.get('overview').data
        for key in ('fees', 'income', 'notices', 'enquiries', 'staff'):
            self.assertIn(key, ov)
        self.auth(self.bursar)
        ov = self.get('overview').data
        self.assertNotIn('staff', ov); self.assertNotIn('enquiries', ov)

    def test_exports_in_every_format(self, _m):
        self.auth(self.head)
        for section in ('overview', 'fees', 'staff', 'income'):
            for fmt, ctype in (('xlsx', 'spreadsheet'), ('pdf', 'pdf'), ('docx', 'wordprocessing'), ('csv', 'csv')):
                r = self.get(section, file=fmt)
                self.assertEqual(r.status_code, 200, (section, fmt))
                self.assertIn(ctype, r['Content-Type'])
        self.assertIn(b'School fees', self.get('income', file='csv').content)
        self.auth(self.bursar)
        self.assertEqual(self.get('staff', file='xlsx').status_code, 403)
