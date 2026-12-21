"""Non-interactive bootstrap for a fresh NISDAS SMS v2 deployment.

Creates a head teacher superuser from INITIAL_ADMIN_* env vars (or arguments),
then seeds the minimum data a working production install needs: the current
academic year, three terms and the school profile row.

Idempotent: safe to run on every deploy.

Usage:
  python manage.py seed_initial_data
  python manage.py seed_initial_data --email head@nisdas.edu.gh --password secret --name "Head Teacher"
"""
import os
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.db import transaction


class Command(BaseCommand):
    help = 'Create the initial head account and seed the minimum production data. Idempotent.'

    def add_arguments(self, parser):
        parser.add_argument('--email', default=None)
        parser.add_argument('--password', default=None)
        parser.add_argument('--name', default=None)
        parser.add_argument('--skip-superuser', action='store_true')

    @transaction.atomic
    def handle(self, *args, **opts):
        self._seed_superuser(opts)
        self._seed_school_profile()
        self._seed_academic_year_and_terms()
        self.stdout.write(self.style.SUCCESS('\n✔ Initial data seeded. The app is ready.'))
        self.stdout.write('   Sign in at: https://<your-domain>/login')

    # ── Superuser ────────────────────────────────────────────
    def _seed_superuser(self, opts):
        if opts.get('skip_superuser'):
            self.stdout.write('↷ Skipping superuser (--skip-superuser).')
            return
        User = get_user_model()
        email = opts.get('email') or os.environ.get('INITIAL_ADMIN_EMAIL') or 'head@nisdas.edu.gh'
        password = opts.get('password') or os.environ.get('INITIAL_ADMIN_PASSWORD') or 'nisdas2026'
        name = opts.get('name') or os.environ.get('INITIAL_ADMIN_NAME') or 'Head Teacher'
        user = User.objects.filter(email__iexact=email).first()
        if user:
            self.stdout.write(f'↷ User {email} already exists — skipping.')
            return
        kwargs = {'email': email, 'full_name': name, 'is_staff': True, 'is_superuser': True}
        try:
            kwargs['role'] = 'head'
        except Exception:
            pass
        user = User(**{k: v for k, v in kwargs.items() if k in [f.name for f in User._meta.get_fields()]})
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f'✔ Created head user: {email}'))
        if password in {'nisdas2026', 'change-me-first-login'}:
            self.stdout.write(self.style.WARNING(
                '  ⚠ Default password in use — change it at first sign-in.'))

    # ── School profile ───────────────────────────────────────
    def _seed_school_profile(self):
        try:
            from schoolsettings.models import SchoolProfile
        except Exception:
            self.stdout.write('↷ SchoolProfile model not available — skipped.')
            return
        p = SchoolProfile.objects.first()
        if p:
            self.stdout.write('↷ School profile already exists — skipping.')
            return
        p = SchoolProfile.objects.create(
            name="Naylor International S.D.A School",
            motto="Learning for life, serving with faith",
            address="Accra, Ghana",
            phone="+233 20 000 0000",
            email="info@nisdas.edu.gh",
        )
        self.stdout.write(self.style.SUCCESS(f'✔ Created school profile: {p.name}'))

    # ── Academic year + terms ────────────────────────────────
    def _seed_academic_year_and_terms(self):
        try:
            from schoolsettings.models import AcademicYear, Term
        except Exception:
            self.stdout.write('↷ AcademicYear / Term models not available — skipped.')
            return
        from datetime import date
        ay = AcademicYear.objects.filter(is_current=True).first()
        if not ay:
            ay = AcademicYear.objects.create(name='2026/2027', start_date=date(2026, 9, 1),
                                             end_date=date(2027, 7, 31), is_current=True)
            self.stdout.write(self.style.SUCCESS(f'✔ Created academic year: {ay.name}'))
        # Three terms if none exist
        if not Term.objects.filter(academic_year=ay).exists():
            for i, (name, s, e) in enumerate([
                ('term_1', date(2026, 9, 1),  date(2026, 12, 20)),
                ('term_2', date(2027, 1, 7),  date(2027, 4, 11)),
                ('term_3', date(2027, 4, 27), date(2027, 7, 31)),
            ]):
                Term.objects.create(academic_year=ay, name=name, start_date=s, end_date=e,
                                    is_current=(i == 0))
            self.stdout.write(self.style.SUCCESS('✔ Created three terms.'))
