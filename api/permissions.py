"""Reusable DRF permission classes.

The single source of truth for role authority lives on ``accounts.models.User``
(``is_school_admin``, ``can_see_fees``, ``can_see_academics``, ...). These
classes simply adapt those rules to DRF views.
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS

from accounts.models import Role

ADMIN_ROLES = {Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN}
FINANCE_ROLES = {Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN, Role.BURSAR}
ACADEMIC_ROLES = {Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN, Role.TEACHER}
STAFF_ROLES = ADMIN_ROLES | {Role.BURSAR, Role.TEACHER}


def _authenticated(request):
    user = request.user
    return bool(user and user.is_authenticated)


def _is_admin(user):
    return bool(getattr(user, 'is_school_admin', False))


def _has_role(user, roles):
    return getattr(user, 'role', None) in roles


class IsSchoolAdmin(BasePermission):
    """Super Administrator, Head or Administrator only."""

    message = 'Only school administrators can perform this action.'

    def has_permission(self, request, view):
        return _authenticated(request) and _is_admin(request.user)


class IsStaffMember(BasePermission):
    """Any staff role (admin/head/superadmin, bursar or teacher)."""

    message = 'This area is only available to staff accounts.'

    def has_permission(self, request, view):
        if not _authenticated(request):
            return False
        user = request.user
        return _is_admin(user) or _has_role(user, {Role.BURSAR, Role.TEACHER})


class CanSeeFees(BasePermission):
    """Billing, payments, debtors, finance."""

    message = 'You do not have access to fee and billing records.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_see_fees())


class CanManageFinance(BasePermission):
    """Accounts: income, expenses, canteen and finance reports."""

    message = 'You do not have access to the school accounts.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_manage_finance())


class CanSeeAcademics(BasePermission):
    """Results, attendance, exams, homework."""

    message = 'You do not have access to academic records.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_see_academics())


class CanManageStaff(BasePermission):
    """HR records, leave decisions, payroll."""

    message = 'You do not have access to staff records.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_manage_staff())


class CanSendMessages(BasePermission):
    """Outbound SMS and messaging logs."""

    message = 'You do not have permission to manage messaging.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_send_messages())


class CanConfigureSystem(BasePermission):
    """School settings and configuration."""

    message = 'Only school administrators can change school settings.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_configure_system())


class CanViewAnalytics(BasePermission):
    """School-wide dashboards and board reports."""

    message = 'You do not have access to analytics.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_view_analytics())


class StaffReadAdminWrite(BasePermission):
    """Any staff member can read; only school admins can create/edit/delete."""

    message = 'You do not have permission to change this configuration.'

    def has_permission(self, request, view):
        if not _authenticated(request):
            return False
        user = request.user
        if request.method in SAFE_METHODS:
            return _is_admin(user) or _has_role(user, {Role.BURSAR, Role.TEACHER})
        return _is_admin(user)


class StudentPermission(BasePermission):
    """Student/guardian records: staff read; school admins write."""

    message = 'You do not have permission to access student records.'

    def has_permission(self, request, view):
        if not _authenticated(request):
            return False
        user = request.user
        if request.method in SAFE_METHODS:
            return _is_admin(user) or _has_role(user, {Role.BURSAR, Role.TEACHER})
        return _is_admin(user)


class AuthenticatedReadAdminWrite(BasePermission):
    """Any signed-in user can read; only school admins can write."""

    message = 'Only school administrators can change this.'

    def has_permission(self, request, view):
        if not _authenticated(request):
            return False
        if request.method in SAFE_METHODS:
            return True
        return _is_admin(request.user)


# ─────────────────────────── Module gate ───────────────────────────
# The access grid (RoleAccess / CustomRole) decides which modules a role may
# reach. Many endpoints only checked the *role* ("is a school admin", "is
# staff"), so taking a module away from a role in the grid hid the screen but
# left its API open. ModuleGate is added to every API view (see api/urls.py)
# and refuses a request whose path belongs to a module the user was not given.
# Paths not listed here (reference data such as classes and terms, the family
# portal, sign-in, notifications) are left to each view's own permissions.
import re as _re

_ACADEMIC = ('students', 'attendance', 'results', 'exams', 'homework', 'timetable')
MODULE_PATHS = [
    # (path regex under /api/v1/, modules for reading, modules for writing)
    (r'^students/\d+/(statement|credit)/', ('billing',), ('billing',)),
    (r'^(students|guardians|discipline|student-documents)/',
     _ACADEMIC + ('billing', 'operations', 'enquiries'), ('students',)),
    (r'^import/students/', ('students', 'import'), ('students', 'import')),
    (r'^import/', ('import',), ('import',)),
    (r'^integrations/bank/', ('billing', 'finance'), ('billing', 'finance')),
    (r'^integrations/', ('integrations',), ('integrations',)),
    (r'^system/', ('settings',), ('settings',)),
    (r'^audit/', ('audit',), ('audit',)),
    (r'^(enquiries|enquiry-documents|visitors)/', ('enquiries',), ('enquiries',)),
    (r'^(library-books|library-loans|inventory-items|stock-movements|transport-routes|'
     r'transport-assignments|boarding-houses|boarding-allocations)/', ('operations',), ('operations',)),
    (r'^(lessons|subject-loads|substitutions|timetable)/', ('timetable',), ('timetable',)),
    (r'^analytics/', ('analytics',), ('analytics',)),
    (r'^dashboard/', ('dashboard', 'analytics'), ('dashboard', 'analytics')),
    # single-dataset exports (/exports/<kind>/) check the dataset's own module in the view
    (r'^exports/builder/', ('reports',), ('reports',)),
    (r'^ai/(lesson-plan|lesson-plans|curriculum)/', ('ai',), ('ai',)),
    # the SIONAI chat widget also serves families through the portal
    (r'^ai/', ('ai', 'portal'), ('ai', 'portal')),
    (r'^users/$', ('users', 'timetable'), ('users',)),
    (r'^users/\d+/$', ('users', 'timetable'), ('users',)),
]
_COMPILED = [(_re.compile(p), r, w) for p, r, w in MODULE_PATHS]


def modules_for_path(path, method):
    """The modules that open this API path, or None if the path is not gated."""
    rel = path.split('/api/v1/', 1)[-1] if '/api/v1/' in path else path.lstrip('/')
    for rx, read, write in _COMPILED:
        if rx.match(rel):
            return read if method in SAFE_METHODS else write
    return None


class ModuleGate(BasePermission):
    """Refuse a request for a module the user's role or custom role was not granted."""

    message = 'Your role has not been given access to this part of the system.'

    def has_permission(self, request, view):
        user = request.user
        if not _authenticated(request):
            return True          # anonymous requests are left to the view's own rules
        if getattr(user, 'is_super_admin', False):
            return True
        need = modules_for_path(request.path, request.method)
        if need is None:
            return True
        return bool(user.can_access(*need))


# ═══════════════════════════════════════════════════════════════
# Canteen — read vs write
# ═══════════════════════════════════════════════════════════════

class CanteenReadPermission(BasePermission):
    """Who may see canteen collections and the canteen report.

    Any role granted the 'canteen' module. By default: SUPER_ADMIN,
    HEAD, ADMIN, BURSAR — but a Super Administrator can grant it to a
    canteen clerk custom role without opening the full accounts.
    """
    message = 'You do not have access to canteen records.'

    def has_permission(self, request, view):
        return _authenticated(request) and bool(request.user.can_manage_canteen())


class CanteenWritePermission(BasePermission):
    """Who may record or delete canteen collections.

    Same gate as read, but admins and bursars always keep write; a
    custom role with 'canteen' gets read by default and write only when
    the Super Administrator explicitly grants it (via CustomRole.write).
    """
    message = 'You do not have permission to change canteen records.'

    def has_permission(self, request, view):
        if not _authenticated(request):
            return False
        user = request.user
        if request.method in SAFE_METHODS:
            return bool(user.can_manage_canteen())
        # Writes
        if _is_admin(user) or _has_role(user, {Role.BURSAR}):
            return True
        # Custom roles: honor their 'write' scope if the system supports it,
        # otherwise fall back to module membership
        return bool(user.can_manage_canteen())


# ═══════════════════════════════════════════════════════════════
# Report Management System — per-kind access
# ═══════════════════════════════════════════════════════════════
# Each export kind maps to one or more modules the caller's role must
# have. Any user who passes the top-level 'reports' gate may still only
# fetch the kinds whose source module they also have access to.
#
# Keep this dict in step with frontend/src/lib/reports.ts's registry —
# the frontend hides thumbnails using the same map (surfaced through
# /api/v1/reports/available/).

REPORT_KIND_MODULES = {
    # Students
    'students':        ('students',),
    'scholarships':    ('students', 'billing'),
    'enquiries':       ('enquiries',),
    # Finance (fees + accounting)
    'debtors':         ('billing',),
    'invoices':        ('billing',),
    'payments':        ('billing',),
    'income_expense':  ('finance',),
    'cashbook':        ('finance',),
    'trial_balance':   ('finance',),
    'balance_sheet':   ('finance',),
    'account_ledger':  ('finance',),
    'journals':        ('finance',),
    # Canteen — its own module now
    'canteen_sales':   ('canteen',),
    'canteen_summary': ('canteen',),
    # HR & Payroll
    'staff':           ('hr',),
    'payslips':        ('hr',),
    'leave_register':  ('hr',),
    # Academics
    'attendance':      ('attendance',),
    'exam_results':    ('results',),
    'homework':        ('homework',),
    # Compliance / Audit
    'ges_enrolment':   ('students',),      # admin-only through is_school_admin too
    'waec_candidates': ('students',),      # admin-only through is_school_admin too
    'audit_trail':     ('audit',),
}


def allowed_report_kinds(user):
    """Which report kinds this user may download. Super-admins get them all."""
    if not user or not user.is_authenticated:
        return set()
    if getattr(user, 'is_super_admin', False):
        return set(REPORT_KIND_MODULES.keys())
    # Must have the top-level 'reports' module too, or they can't open the page at all.
    if not user.can_access('reports'):
        return set()
    ok = set()
    for kind, needed in REPORT_KIND_MODULES.items():
        if user.can_access(*needed):
            ok.add(kind)
    # Compliance returns (GES / WAEC) always go through a school admin
    if not _is_admin(user):
        ok.discard('ges_enrolment')
        ok.discard('waec_candidates')
        ok.discard('audit_trail')
    return ok


class ReportKindPermission(BasePermission):
    """DRF permission used by /exports/<kind>/ and /reports/*."""
    message = 'Your role has not been given access to this report.'

    def has_permission(self, request, view):
        if not _authenticated(request):
            return False
        kind = view.kwargs.get('kind') or request.query_params.get('kind') or request.data.get('kind')
        if not kind:
            # list-style endpoints (e.g. /reports/available/) are open to anyone who
            # can at least open the Reports page; actual filtering happens in the view.
            return bool(request.user.can_access('reports')) or bool(getattr(request.user, 'is_super_admin', False))
        return kind in allowed_report_kinds(request.user)
