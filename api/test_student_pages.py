"""Students pages: import with template, guardians and checks; rollover summary; ID cards for chosen pupils."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile

from api.tests import ApiTestBase
from students.models import Student, Guardian

URL = '/api/v1/import/students/'


class StudentImportPageTests(ApiTestBase):
    def test_template_and_columns(self):
        self.auth(self.admin)
        r = self.client.get(URL)
        self.assertEqual(r.status_code, 200)
        self.assertIn('text/csv', r['Content-Type'])
        head = r.content.decode('utf-8-sig').splitlines()[0]
        self.assertTrue(head.startswith('full_name,gender,class'))
        self.assertIn('guardian_phone', head)
        r = self.client.get(URL, {'columns': 1})
        self.assertEqual(r.data['columns'][0]['key'], 'full_name')
        self.auth(self.teacher)
        self.assertEqual(self.client.get(URL).status_code, 403)

    def test_preview_flags_problems_and_warnings_then_imports_with_guardian(self):
        self.auth(self.admin)
        csv_text = ('Full Name,Sex,Class,DOB,Guardian Name,Guardian Relationship,Guardian Phone,Region,Stage\n'
                    'Yaw Asante,Male,JHS 1A,14/03/2014,Kojo Asante,father,241234567,Ashanti,\n'
                    'Ama Mensah,F,JHS 1A,,,,,,\n'                       # same name as a pupil on file
                    'Bad Row,X,Nowhere,31/02/2014,,,0244,,graduated\n')
        up = SimpleUploadedFile('kids.csv', csv_text.encode('utf-8-sig'), content_type='text/csv')
        r = self.client.post(URL, {'file': up, 'dry_run': 'true'}, format='multipart')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['total'], r.data['valid'], r.data['invalid']), (3, 2, 1))
        rows = {p['full_name']: p for p in r.data['preview']}
        self.assertEqual(rows['Yaw Asante']['guardian_phone'], '0241234567')      # leading 0 restored
        self.assertTrue(any('already on file' in w for w in rows['Ama Mensah']['warnings']))
        bad = ' '.join(rows['Bad Row']['errors'])
        for part in ('Gender', 'not set up', 'Date of birth', 'Stage', 'without a guardian name'):
            self.assertIn(part, bad)
        self.assertFalse(Student.objects.filter(full_name='Yaw Asante').exists())

        up = SimpleUploadedFile('kids.csv', csv_text.encode('utf-8-sig'), content_type='text/csv')
        r = self.client.post(URL, {'file': up}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['created'], 2)
        yaw = Student.objects.get(full_name='Yaw Asante')
        self.assertEqual((yaw.gender, yaw.school_class, yaw.region, yaw.stage), ('M', self.klass, 'Ashanti', 'enrolled'))
        g = Guardian.objects.get(student=yaw)
        self.assertEqual((g.name, g.relationship, g.is_primary), ('Kojo Asante', 'father', True))

    def test_excel_upload(self):
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active
        ws.append(['full_name', 'gender', 'class', 'admission_no'])
        ws.append(['Esi Xlsx', 'F', 'JHS 1B', 'XL/1'])
        buf = io.BytesIO(); wb.save(buf)
        self.auth(self.admin)
        up = SimpleUploadedFile('kids.xlsx', buf.getvalue())
        r = self.client.post(URL, {'file': up}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Student.objects.get(admission_no='XL/1').school_class, self.klass_b)

    def test_wrong_file_type_and_missing_name_column(self):
        self.auth(self.admin)
        r = self.client.post(URL, {'file': SimpleUploadedFile('a.pdf', b'%PDF')}, format='multipart')
        self.assertEqual(r.status_code, 400)
        r = self.client.post(URL, {'file': SimpleUploadedFile('a.csv', b'pupil,sex\nA,F\n')}, format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn('full_name', r.data['detail'])


class RolloverSummaryAndCardsTests(ApiTestBase):
    def test_summary_lists_classes_in_order_with_progress(self):
        self.auth(self.admin)
        r = self.client.get('/api/v1/students/rollover/', {'summary': 1})
        self.assertEqual(r.status_code, 200, r.data)
        names = [c['name'] for c in r.data['classes']]
        self.assertEqual(names[:2], ['JHS 1A', 'JHS 1B'])
        a = r.data['classes'][0]
        self.assertEqual((a['on_roll'], a['done'], a['next_class']), (1, 0, 'JHS 1B'))
        r = self.client.post('/api/v1/students/rollover/', {'school_class': self.klass.id, 'to_class': self.klass_b.id,
                                                           'decisions': {str(self.student.id): 'promote'}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.get('/api/v1/students/rollover/', {'summary': 1})
        self.assertEqual(r.data['classes'][0]['done'], 1)
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/students/rollover/', {'summary': 1}).status_code, 403)

    def test_id_cards_for_chosen_pupils(self):
        other = Student.objects.create(admission_no='NIS/2026/0002', full_name='Kofi B', gender='M', school_class=self.klass_b)
        self.auth(self.admin)
        r = self.client.get('/api/v1/students/id-cards/', {'ids': f'{self.student.id},{other.id}'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))


class AddStudentTests(ApiTestBase):
    def test_admission_number_is_given_when_left_blank(self):
        self.auth(self.admin)
        r = self.client.post('/api/v1/students/', {'full_name': 'New Pupil', 'gender': 'F', 'school_class': self.klass.id}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertRegex(r.data['admission_no'], r'^NIS/\d{4}/\d{4}$')
        r = self.client.post('/api/v1/students/', {'full_name': 'Other', 'gender': 'M', 'admission_no': ''}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/v1/students/', {'full_name': 'Dup', 'gender': 'M', 'admission_no': 'NIS/2026/0001'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(f'/api/v1/students/{self.student.id}/', {'admission_no': ''}, format='json')
        self.assertEqual(r.status_code, 400)
