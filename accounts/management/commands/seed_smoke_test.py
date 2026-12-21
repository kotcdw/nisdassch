"""Realistic smoke-test data for a fresh production install.

Creates a handful of each core entity so the admin can sign in, click around,
and verify every module works before switching DNS or training staff.

Idempotent-ish: skips users that already exist, but will add pupils every
run — intended to be run ONCE on a fresh DB.

Usage:  python manage.py seed_smoke_test
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User, Role


# A small pool of plausible Ghanaian names so demo data looks real
FIRST_NAMES = [
    'Kofi', 'Akosua', 'Yaw', 'Ama', 'Kwame', 'Abena', 'Kojo', 'Adwoa',
    'Kwesi', 'Esi', 'Kwabena', 'Afia', 'Fiifi', 'Akua', 'Nana', 'Serwaa',
    'Yaa', 'Araba', 'Mensah', 'Efua',
]
LAST_NAMES = [
    'Owusu', 'Boateng', 'Asante', 'Agyeman', 'Darko', 'Mensah', 'Danso',
    'Appiah', 'Addai', 'Osei', 'Amoah', 'Frimpong', 'Nkrumah', 'Adu',
]


def _pick_full_name():
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


class Command(BaseCommand):
    help = 'Seed a fresh install with realistic smoke-test data.'

    def add_arguments(self, parser):
        parser.add_argument('--students', type=int, default=30,
                            help='Number of pupils to create (default 30).')
        parser.add_argument('--staff', type=int, default=6,
                            help='Number of teachers to create (default 6).')
        parser.add_argument('--yes', action='store_true',
                            help='Skip the confirm prompt.')

    @transaction.atomic
    def handle(self, *args, **opts):
        if not opts['yes']:
            self.stdout.write('This will add demo pupils and teachers to the database.')
            if input('Continue? [y/N] ').strip().lower() != 'y':
                self.stdout.write('Aborted.'); return

        random.seed(42)  # repeatable names run-to-run

        # 1) Make sure an administrator exists
        admin_email = 'admin@nisdas.edu.gh'
        if not User.objects.filter(email=admin_email).exists():
            u = User(
                email=admin_email, full_name='School Administrator',
                role=Role.SUPER_ADMIN, is_staff=True, is_superuser=True,
            )
            u.password = make_password('ChangeMe!2026')
            u.save()
            self.stdout.write(self.style.SUCCESS(
                f'→ Admin created: {admin_email} / ChangeMe!2026 (change at first sign-in)'))

        # 2) Teachers
        n_teachers = 0
        for _ in range(opts['staff']):
            name = _pick_full_name()
            email = f"{name.lower().replace(' ', '.')}@nisdas.edu.gh"
            if User.objects.filter(email=email).exists():
                continue
            u = User(email=email, full_name=name, role=Role.TEACHER, is_active=True)
            u.password = make_password('ChangeMe!2026')
            u.save()
            n_teachers += 1
        self.stdout.write(f'  Teachers added: {n_teachers}')

        # 3) Classes + pupils + guardians
        try:
            from students.models import Student, Guardian
        except Exception:
            self.stdout.write(self.style.WARNING('students app not installed; skipping pupils.'))
            return

        # Find or create 3 classes if the schema provides SchoolClass
        try:
            from academics.models import SchoolClass  # type: ignore
        except Exception:
            SchoolClass = None  # type: ignore

        classes = []
        if SchoolClass is not None:
            for name in ['Class 1', 'Class 2', 'Class 3']:
                c, _ = SchoolClass.objects.get_or_create(name=name)
                classes.append(c)

        today = date.today()
        n_pupils = 0
        for i in range(opts['students']):
            name = _pick_full_name()
            dob = today.replace(year=today.year - random.randint(6, 12))
            adm = f'NIS/{today.year}/{1000 + i:04d}'
            if Student.objects.filter(admission_number=adm).exists():
                continue
            kwargs = dict(
                admission_number=adm,
                full_name=name,
                gender=random.choice(['M', 'F']),
                date_of_birth=dob,
            )
            if classes:
                kwargs['current_class'] = random.choice(classes)
            s = Student.objects.create(**kwargs)

            # One guardian each
            g_name = _pick_full_name().split()[-1]
            Guardian.objects.create(
                student=s,
                full_name=f'{g_name} ({name.split()[-1]} guardian)',
                phone=f'+233244{random.randint(100000, 999999)}',
                email=f'{g_name.lower()}.guardian@example.com',
                is_primary=True,
                relationship='Parent',
            )
            n_pupils += 1
        self.stdout.write(f'  Pupils added: {n_pupils}')

        self.stdout.write(self.style.SUCCESS('✔ Smoke-test seed complete.'))
        self.stdout.write('')
        self.stdout.write('Next steps:')
        self.stdout.write('  1. Sign in at /  with admin@nisdas.edu.gh / ChangeMe!2026')
        self.stdout.write('  2. Change the password immediately.')
        self.stdout.write('  3. Visit Students, Billing, Analytics to check data flows.')
        self.stdout.write('  4. Send a test SMS from Billing Tools.')
        self.stdout.write('  5. Trigger a manual backup:  python manage.py backup_database')
