"""Promote an existing user to Super Administrator.

    python manage.py make_superadmin head@nisdas.edu.gh
    python manage.py make_superadmin head@nisdas.edu.gh --no-django-admin
    python manage.py make_superadmin --list
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.models import Role


class Command(BaseCommand):
    help = 'Promote an existing user to Super Administrator (full system access).'

    def add_arguments(self, parser):
        parser.add_argument('email', nargs='?', help='Email of the user to promote')
        parser.add_argument('--list', action='store_true',
                            help='List current Super Administrators and exit')
        parser.add_argument('--no-django-admin', action='store_true',
                            help='Grant the role without Django admin panel access')
        parser.add_argument('--revoke', action='store_true',
                            help='Demote to Administrator instead of promoting')

    def handle(self, *args, **opts):
        User = get_user_model()

        if opts['list']:
            supers = User.objects.filter(role=Role.SUPER_ADMIN) | User.objects.filter(is_superuser=True)
            supers = supers.distinct()
            if not supers:
                self.stdout.write(self.style.WARNING('No Super Administrators exist.'))
                return
            self.stdout.write(self.style.MIGRATE_HEADING('Super Administrators:'))
            for u in supers:
                flags = []
                if u.role == Role.SUPER_ADMIN:
                    flags.append('role')
                if u.is_superuser:
                    flags.append('django-superuser')
                self.stdout.write(f'  {u.full_name} <{u.email}>  [{", ".join(flags)}]')
            return

        email = (opts.get('email') or '').strip().lower()
        if not email:
            raise CommandError('Give an email address, or use --list.')

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise CommandError(f'No user with email {email}')

        if opts['revoke']:
            user.role = Role.ADMIN
            user.is_superuser = False
            user.save(update_fields=['role', 'is_superuser'])
            self.stdout.write(self.style.SUCCESS(
                f'{user.full_name} is now an Administrator (Super Admin revoked).'))
            return

        user.role = Role.SUPER_ADMIN
        user.is_staff = True
        if not opts['no_django_admin']:
            user.is_superuser = True
        user.save(update_fields=['role', 'is_staff', 'is_superuser'])

        self.stdout.write(self.style.SUCCESS(
            f'{user.full_name} <{user.email}> is now a Super Administrator.'))
        self.stdout.write('  Full access to every module and record.')
        if opts['no_django_admin']:
            self.stdout.write('  Django admin panel: not granted (--no-django-admin).')
        else:
            self.stdout.write('  Django admin panel: granted.')
