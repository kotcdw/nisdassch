"""Word (.docx) copies of reports and documents: same content as the PDF."""
import io
import zipfile

from api.tests import ApiTestBase
from finance.models import Income, IncomeType

DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def docx_text(content):
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        return z.read('word/document.xml').decode('utf-8')


class WordExportTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.auth(self.admin)

    def test_table_report_as_word(self):
        t = IncomeType.objects.create(name='Uniform sales')
        Income.objects.create(income_type=t, amount='250.00', date='2026-11-02', received_from='Kofi & Sons')
        r = self.client.get('/api/v1/finance/export/income/', {'file': 'docx'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], DOCX)
        self.assertIn('.docx', r['Content-Disposition'])
        xml = docx_text(r.content)
        self.assertIn('Uniform sales', xml)
        self.assertIn('Kofi &amp; Sons', xml)       # text, not markup
        # the PDF is unchanged
        r = self.client.get('/api/v1/finance/export/income/', {'file': 'pdf'})
        self.assertTrue(r.content.startswith(b'%PDF'))

    def test_invoice_receipt_as_word_and_pdf(self):
        r = self.client.get(f'/api/v1/invoices/{self.invoice.id}/pdf/', {'kind': 'receipt', 'file': 'docx'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], DOCX)
        xml = docx_text(r.content)
        self.assertIn(self.invoice.number, xml)
        self.assertIn('Tuition', xml)
        self.assertIn(self.student.full_name, xml)
        r = self.client.get(f'/api/v1/invoices/{self.invoice.id}/pdf/', {'kind': 'receipt'})
        self.assertTrue(r.content.startswith(b'%PDF'))

    def test_parent_word_receipt_respects_access(self):
        self.auth(self.outsider)
        r = self.client.get(f'/api/v1/invoices/{self.invoice.id}/pdf/', {'kind': 'receipt', 'file': 'docx'})
        self.assertEqual(r.status_code, 403)
        self.auth(self.parent)
        r = self.client.get(f'/api/v1/invoices/{self.invoice.id}/pdf/', {'kind': 'receipt', 'file': 'docx'})
        self.assertEqual(r.status_code, 200)

    def test_debtors_and_statement_as_word(self):
        r = self.client.get('/api/v1/billing/debtors/', {'file': 'docx'})
        self.assertEqual(r.status_code, 200)
        self.assertIn(self.student.full_name, docx_text(r.content))
        r = self.client.get(f'/api/v1/students/{self.student.id}/statement/', {'file': 'docx'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], DOCX)
