"""Custom User model for NISDAS SMS v2.

Email is the login identifier (not username). Every user has a role
that gates which parts of the system they can see and do.
"""
from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class Role(models.TextChoices):
    SUPER_ADMIN = 'superadmin', 'Super Administrator'
    HEAD      = 'head',    'Headmaster / Head'
    ADMIN     = 'admin',   'Administrator'
    BURSAR    = 'bursar',  'Bursar / Accounts'
    TEACHER   = 'teacher', 'Teacher'
    PARENT    = 'parent',  'Parent / Guardian'
    STUDENT   = 'student', 'Student'


# ─────────────────────────── Modules ───────────────────────────
# Every part of the system a role can be let into. The key is the
# module's route (so the frontend and the router agree with the
# backend without a second list to keep in step); the group is only
# for laying the access grid out on screen.

MODULES = [
    # key            label                        group
    ('dashboard',    'Dashboard',                 'Overview'),
    ('students',     'Students',                  'Students'),
    ('enquiries',    'Enquiries & admissions',    'Students'),
    ('attendance',   'Attendance',                'Academics'),
    ('timetable',    'Timetable',                 'Academics'),
    ('homework',     'Homework',                  'Academics'),
    ('exams',        'Exams',                     'Academics'),
    ('results',      'Results & report cards',    'Academics'),
    ('billing',      'Fees & billing',            'Finance'),
    ('finance',      'Accounts: income & expenses', 'Finance'),
    ('canteen',      'Canteen collections',         'Finance'),
    ('operations',   'Library & inventory',       'Operations'),
    ('news',         'News & announcements',      'Communication'),
    ('calendar',     'Calendar',                  'Communication'),
    ('messaging',    'Messaging / SMS',           'Communication'),
    ('hr',           'Staff & HR',                'Administration'),
    ('reports',      'Reports & exports',         'Administration'),
    ('audit',        'Audit trail',               'Administration'),
    ('analytics',    'Analytics',                 'Administration'),
    ('import',       'Bulk import',               'Administration'),
    ('integrations', 'Integrations',              'Administration'),
    ('settings',     'School settings',           'Administration'),
    ('users',        'User management',           'Administration'),
    ('ai',           'SIONAI assistant',          'SIONAI'),
    ('portal',       'Family portal',             'Family'),
]
MODULE_KEYS = [m[0] for m in MODULES]
MODULE_LABELS = {m[0]: m[1] for m in MODULES}

# What each role may reach until the Super Administrator says otherwise.
# Only the Super Administrator starts with everything: School settings,
# Bulk import, Integrations and User management are granted, never assumed.
DEFAULT_ROLE_MODULES = {
    Role.SUPER_ADMIN: list(MODULE_KEYS),
    Role.HEAD: [
        'dashboard', 'students', 'enquiries', 'attendance', 'timetable', 'homework',
        'exams', 'results', 'billing', 'finance', 'canteen', 'operations', 'news', 'calendar', 'messaging',
        'hr', 'reports', 'audit', 'analytics', 'ai',
    ],
    Role.ADMIN: [
        'dashboard', 'students', 'enquiries', 'attendance', 'timetable', 'homework',
        'exams', 'results', 'billing', 'finance', 'canteen', 'operations', 'news', 'calendar', 'messaging',
        'hr', 'reports', 'analytics', 'ai',
    ],
    Role.BURSAR: [
        'dashboard', 'students', 'billing', 'finance', 'canteen', 'operations', 'reports', 'analytics',
        'messaging', 'calendar', 'news', 'ai',
    ],
    Role.TEACHER: [
        'dashboard', 'students', 'attendance', 'timetable', 'homework', 'exams',
        'results', 'calendar', 'news', 'ai',
    ],
    # Families see their own children's results, fees and homework through
    # the portal, which has its own guarded endpoints. They are deliberately
    # not given the staff modules of the same name.
    Role.PARENT: ['portal', 'news', 'calendar'],
    Role.STUDENT: ['portal', 'news', 'calendar'],
}


class RoleAccess(models.Model):
    """Which modules a role may reach — set by the Super Administrator.

    One row per role. A role with no row falls back to
    ``DEFAULT_ROLE_MODULES``, so the system works before anyone opens
    the access grid. The Super Administrator is never read from this
    table: that role always holds every module.
    """
    role = models.CharField(max_length=16, choices=Role.choices, unique=True)
    modules = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='role_access_changes')

    class Meta:
        ordering = ['role']
        verbose_name_plural = 'Role access'

    def __str__(self):
        return f'{self.get_role_display()} — {len(self.modules or [])} module(s)'

    @classmethod
    def all_grants(cls):
        """Every role's modules in one query — grants first, defaults after.

        Listing users asked this question once per user, which is a query
        per row. There are only a handful of roles, so read them together.
        """
        stored = {r.role: [m for m in (r.modules or []) if m in MODULE_KEYS]
                  for r in cls.objects.all()}
        out = {}
        for value, _label in Role.choices:
            if value == Role.SUPER_ADMIN:
                out[value] = list(MODULE_KEYS)
            elif value in stored:
                out[value] = stored[value]
            else:
                out[value] = list(DEFAULT_ROLE_MODULES.get(value, []))
        return out

    @classmethod
    def modules_for(cls, role):
        """The module keys this role may reach, grants first, defaults after."""
        if role == Role.SUPER_ADMIN:
            return list(MODULE_KEYS)
        row = cls.objects.filter(role=role).first()
        if row is not None:
            return [m for m in (row.modules or []) if m in MODULE_KEYS]
        return list(DEFAULT_ROLE_MODULES.get(role, []))


class CustomRole(models.Model):
    """A role the school defines itself, e.g. "Accounts clerk" or "Exams officer".

    It builds on one of the built-in roles (``base_role``), which decides
    the record-level rules (a teacher-based role only sees its own
    classes), and carries its own list of modules. A user given a custom
    role reaches exactly those modules.
    """
    name = models.CharField(max_length=60, unique=True)
    base_role = models.CharField(max_length=16, choices=Role.choices, default=Role.TEACHER)
    description = models.CharField(max_length=240, blank=True)
    modules = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def module_list(self):
        return [m for m in (self.modules or []) if m in MODULE_KEYS]


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError('An email address is required')
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault('is_staff', False)
        extra.setdefault('is_superuser', False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password, **extra):
        extra.setdefault('is_staff', True)
        extra.setdefault('is_superuser', True)
        extra.setdefault('role', Role.SUPER_ADMIN)
        if extra.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True')
        if extra.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True')
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    email      = models.EmailField(unique=True)
    full_name  = models.CharField(max_length=120)
    role       = models.CharField(max_length=16, choices=Role.choices, default=Role.PARENT)
    custom_role = models.ForeignKey('accounts.CustomRole', on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='users',
                                    help_text='Optional school-defined role. Its modules replace the base role\'s.')
    phone      = models.CharField(max_length=24, blank=True)
    avatar     = models.ImageField(upload_to='avatars/', blank=True, null=True)

    is_active  = models.BooleanField(default=True)
    is_staff   = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    last_login_ip = models.GenericIPAddressField(blank=True, null=True)

    # Consent / policy acceptance
    privacy_accepted_at = models.DateTimeField(blank=True, null=True,
        help_text='When the user accepted the privacy notice + terms. Null until they do.')
    privacy_accepted_version = models.CharField(max_length=20, blank=True, default='',
        help_text='Version of the policy they accepted (e.g. 2026-12).')
    must_change_password = models.BooleanField(default=False,
        help_text='Force the user to change their password at next sign-in (e.g. after admin reset).')

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    objects = UserManager()

    class Meta:
        ordering = ['full_name']

    def __str__(self):
        return f'{self.full_name} <{self.email}>'

    @property
    def initials(self):
        parts = self.full_name.replace('.', ' ').split()
        if not parts:
            return 'U'
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    @property
    def role_label(self):
        if self.custom_role_id and self.custom_role:
            return self.custom_role.name
        return self.get_role_display()

    # ── Authority ───────────────────────────────────────────────
    # Single source of truth. Every gate in the project resolves
    # through these; a Super Administrator short-circuits to True.

    @property
    def is_super_admin(self):
        """Unrestricted access to every module and record.

        True for the Super Administrator role and for any Django
        superuser, so an existing superuser is never locked out.
        """
        return self.role == Role.SUPER_ADMIN or bool(self.is_superuser)

    @property
    def is_school_admin(self):
        """Super Admin, Head or Administrator — school-wide authority."""
        return self.is_super_admin or self.role in {Role.HEAD, Role.ADMIN}

    def has_role(self, *roles):
        """True if the user holds any of `roles`. Super Admin always passes."""
        if self.is_super_admin:
            return True
        return self.role in {getattr(r, 'value', r) for r in roles}

    # ── Module capabilities ─────────────────────────────────────
    # Each one asks the same question: is this module granted to my
    # role? The grants live in RoleAccess and are the Super
    # Administrator's to change; a Super Administrator passes every
    # check without consulting them.

    @property
    def allowed_modules(self):
        """Module keys this user may reach. Cached for the request."""
        if self.is_super_admin:
            return list(MODULE_KEYS)
        cached = getattr(self, '_allowed_modules', None)
        if cached is None:
            if self.custom_role_id and self.custom_role:
                cached = self.custom_role.module_list
            else:
                cached = RoleAccess.modules_for(self.role)
            self._allowed_modules = cached
        return cached

    def can_access(self, *modules):
        """True if the user may reach any of the named modules."""
        if self.is_super_admin:
            return True
        allowed = set(self.allowed_modules)
        return any(m in allowed for m in modules)

    def can_see_fees(self):
        """Billing, payments, debtors, finance."""
        return self.can_access('billing')

    def can_manage_finance(self):
        """Non-fee income, expenses and finance reports."""
        return self.can_access('finance')

    def can_manage_canteen(self):
        """Canteen collections and daily receipts."""
        return self.can_access('canteen')

    def can_see_academics(self):
        """Results, attendance, exams, comments."""
        return self.can_access('results', 'attendance', 'exams')

    def can_manage_staff(self):
        """HR records, leave decisions, payroll."""
        return self.can_access('hr')

    def can_send_messages(self):
        """Outbound SMS — spends real credit, so it stays narrow."""
        return self.can_access('messaging')

    def can_configure_system(self):
        """School settings, roles, configurations."""
        return self.can_access('settings')

    def can_view_analytics(self):
        """School-wide dashboards and board reports."""
        return self.can_access('analytics')

    def can_manage_users(self):
        """Create accounts and change roles. Super Administrator by default."""
        return self.can_access('users')


class AuditLog(models.Model):
    """Who did what, when — for sensitive records such as scores, fees and payments."""
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='audit_logs')
    action = models.CharField(max_length=40, db_index=True)
    entity = models.CharField(max_length=60, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    summary = models.CharField(max_length=255)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['action', 'created_at'])]

    def __str__(self):
        return f'{self.created_at:%Y-%m-%d %H:%M} · {self.action} · {self.summary}'


# Importing here keeps the model registered with the accounts app even
# though it lives in its own file for readability.
from accounts.data_request_model import DataSubjectRequest  # noqa: F401,E402


# TotpDevice lives in its own file for readability but is registered with
# the accounts app via this import.
from accounts.totp_models import TotpDevice  # noqa: F401,E402
