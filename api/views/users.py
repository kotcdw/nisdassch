"""User management and role-based module access.

Creating accounts, assigning roles and deciding which modules a role
may reach are Super Administrator powers. Everything here resolves
through ``accounts.models.RoleAccess`` and ``User.can_access`` so the
backend and the sidebar never disagree about who may see what.
"""
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from accounts.models import (
    DEFAULT_ROLE_MODULES, MODULES, MODULE_KEYS, CustomRole, Role, RoleAccess, User,
)


class IsSuperAdmin(BasePermission):
    """The Super Administrator alone."""

    message = 'Only the Super Administrator can do this.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_super_admin)


class CanManageUsers(BasePermission):
    """Anyone granted the User management module (Super Admin always)."""

    message = 'You do not have access to user management.'

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return bool(user.can_manage_users())
        return bool(user.is_super_admin)


def _user_payload(u, grants=None):
    modules = (grants or {}).get(u.role) if grants else None
    if u.custom_role_id:
        modules = None   # the custom role's own list, via allowed_modules
    if u.is_super_admin:
        modules = list(MODULE_KEYS)
    return {
        'id': u.id,
        'email': u.email,
        'full_name': u.full_name,
        'role': u.role,
        'role_label': u.role_label,
        'base_role_label': u.get_role_display(),
        'custom_role': u.custom_role_id,
        'custom_role_name': u.custom_role.name if u.custom_role_id else None,
        'phone': u.phone,
        'avatar': u.avatar.url if u.avatar else None,
        'is_active': u.is_active,
        'is_super_admin': u.is_super_admin,
        'date_joined': u.date_joined,
        'last_login': u.last_login,
        'modules': modules if modules is not None else u.allowed_modules,
    }


def _send_welcome_email(user, actor_name):
    """Welcome a newly-created account with sign-in and help links."""
    from django.conf import settings
    from django.core.mail import send_mail
    try:
        base = (getattr(settings, 'FRONTEND_BASE_URL', '') or '').rstrip('/')
        signin   = f'{base}/signin'       if base else '/signin'
        help_url = f'{base}/help#first-steps' if base else '/help#first-steps'
        body = (
            f'Hello {user.full_name or user.email},\n\n'
            f'{actor_name} has created a NISDAS account for you as {user.get_role_display()}.\n\n'
            f'Sign in here:            {signin}\n'
            f'Your username (email):   {user.email}\n\n'
            f'For a quick orientation on how to use NISDAS, read our first-steps guide:\n'
            f'  {help_url}\n\n'
            f'If you did not expect this email, reply to let us know — we will close the account.\n\n'
            f'— NISDAS\n'
        )
        send_mail('Welcome to NISDAS', body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    except Exception:
        pass


class UserAdminView(APIView):
    """List and create staff accounts.

    GET  → every account, plus the role catalogue for the picker.
    POST → a new account (Super Administrator only).
    """
    permission_classes = [CanManageUsers]

    def get(self, request):
        users = User.objects.select_related('custom_role').order_by('full_name')
        grants = RoleAccess.all_grants()
        return Response({
            'users': [_user_payload(u, grants) for u in users],
            'roles': [
                {'value': v, 'label': l, 'modules': grants[v]}
                for v, l in Role.choices
            ],
            'custom_roles': [_custom_role_payload(r) for r in CustomRole.objects.all()],
            'can_edit': bool(request.user.is_super_admin),
        })

    def post(self, request):
        d = request.data
        email = (d.get('email') or '').strip().lower()
        full_name = (d.get('full_name') or '').strip()
        role = d.get('role') or Role.TEACHER
        custom = None
        if d.get('custom_role'):
            custom = CustomRole.objects.filter(pk=d.get('custom_role')).first()
            if not custom:
                return Response({'detail': 'That custom role does not exist.'}, status=400)
            role = custom.base_role
        password = d.get('password') or ''

        if not email or not full_name:
            return Response({'detail': 'A name and an email address are required.'}, status=400)
        if role not in dict(Role.choices):
            return Response({'detail': 'That role does not exist.'}, status=400)
        if User.objects.filter(email__iexact=email).exists():
            return Response({'detail': 'An account with that email already exists.'}, status=400)
        if not password:
            return Response({'detail': 'Set a first password for the account.'}, status=400)
        try:
            validate_password(password)
        except DjangoValidationError as e:
            return Response({'detail': ' '.join(e.messages)}, status=400)

        user = User.objects.create_user(
            email=email, password=password, full_name=full_name,
            role=role, phone=(d.get('phone') or '').strip(),
            is_staff=role in {Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN},
        )
        if custom:
            user.custom_role = custom
            user.save(update_fields=['custom_role'])
        if role == Role.SUPER_ADMIN:
            user.is_superuser = True
            user.save(update_fields=['is_superuser'])
        log_audit(request.user, 'user.create', entity='User', object_id=user.id,
                  summary=f'Created {user.full_name} as {user.get_role_display()}')
        # Welcome email with a sign-in link and the first-steps guide
        _send_welcome_email(user, actor_name=getattr(request.user, 'full_name', '') or 'Your school administrator')
        return Response(_user_payload(user), status=status.HTTP_201_CREATED)


class UserAdminDetailView(APIView):
    """Change or deactivate one account (Super Administrator only)."""
    permission_classes = [IsSuperAdmin]

    def _get(self, pk):
        return User.objects.filter(pk=pk).first()

    def patch(self, request, pk):
        user = self._get(pk)
        if not user:
            return Response({'detail': 'Account not found.'}, status=404)
        d = request.data
        changed = []

        if 'full_name' in d and d['full_name'].strip():
            user.full_name = d['full_name'].strip(); changed.append('full_name')
        if 'phone' in d:
            user.phone = (d['phone'] or '').strip(); changed.append('phone')
        if 'role' in d and d['role'] != user.role:
            if d['role'] not in dict(Role.choices):
                return Response({'detail': 'That role does not exist.'}, status=400)
            # Don't let the last Super Administrator demote themselves out
            # of the system — someone has to be able to grant access.
            if user.is_super_admin and d['role'] != Role.SUPER_ADMIN and _super_admin_count() <= 1:
                return Response({'detail': 'This is the only Super Administrator. '
                                           'Promote someone else first.'}, status=400)
            user.role = d['role']
            user.is_staff = d['role'] in {Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN}
            user.is_superuser = d['role'] == Role.SUPER_ADMIN
            changed += ['role', 'is_staff', 'is_superuser']
        if 'custom_role' in d:
            cr_id = d.get('custom_role') or None
            if cr_id:
                custom = CustomRole.objects.filter(pk=cr_id).first()
                if not custom:
                    return Response({'detail': 'That custom role does not exist.'}, status=400)
                if user.is_super_admin and _super_admin_count() <= 1:
                    return Response({'detail': 'This is the only Super Administrator. '
                                               'Promote someone else first.'}, status=400)
                user.custom_role = custom
                user.role = custom.base_role
                user.is_staff = custom.base_role in {Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN}
                user.is_superuser = custom.base_role == Role.SUPER_ADMIN
                changed += ['custom_role', 'role', 'is_staff', 'is_superuser']
            elif user.custom_role_id:
                user.custom_role = None
                changed.append('custom_role')
        if 'is_active' in d and bool(d['is_active']) != user.is_active:
            if not d['is_active'] and user.is_super_admin and _super_admin_count() <= 1:
                return Response({'detail': 'This is the only Super Administrator and '
                                           'cannot be deactivated.'}, status=400)
            user.is_active = bool(d['is_active']); changed.append('is_active')

        if changed:
            user.save(update_fields=list(dict.fromkeys(changed)))
            log_audit(request.user, 'user.update', entity='User', object_id=user.id,
                      summary=f'Updated {user.full_name}', details={'fields': changed})
        return Response(_user_payload(user))

    def post(self, request, pk):
        """Set a new password for the account."""
        user = self._get(pk)
        if not user:
            return Response({'detail': 'Account not found.'}, status=404)
        password = request.data.get('password') or ''
        if not password:
            return Response({'detail': 'Enter the new password.'}, status=400)
        try:
            validate_password(password, user=user)
        except DjangoValidationError as e:
            return Response({'detail': ' '.join(e.messages)}, status=400)
        user.set_password(password)
        user.save(update_fields=['password'])
        log_audit(request.user, 'user.password_reset', entity='User', object_id=user.id,
                  summary=f'Reset the password for {user.full_name}')
        return Response({'detail': f'New password set for {user.full_name}.'})


def _super_admin_count():
    return User.objects.filter(role=Role.SUPER_ADMIN, is_active=True).count() or \
        User.objects.filter(is_superuser=True, is_active=True).count()


class RoleAccessView(APIView):
    """The access grid: which modules each role may reach.

    GET → the module catalogue and every role's current grants.
    PUT → replace one role's grants (Super Administrator only).
    """
    permission_classes = [CanManageUsers]

    def get(self, request):
        grants = RoleAccess.all_grants()
        counts = {r['role']: r['n'] for r in
                  User.objects.values('role').annotate(n=Count('id'))}
        return Response({
            'modules': [{'key': k, 'label': l, 'group': g} for k, l, g in MODULES],
            'roles': [
                {
                    'value': v,
                    'label': l,
                    'modules': grants[v],
                    'locked': v == Role.SUPER_ADMIN,
                    'users': counts.get(v, 0),
                }
                for v, l in Role.choices
            ],
            'can_edit': bool(request.user.is_super_admin),
        })

    def put(self, request):
        if not request.user.is_super_admin:
            return Response({'detail': 'Only the Super Administrator can change module access.'},
                            status=403)
        role = request.data.get('role')
        if role not in dict(Role.choices):
            return Response({'detail': 'That role does not exist.'}, status=400)
        if role == Role.SUPER_ADMIN:
            return Response({'detail': 'The Super Administrator always holds every module.'},
                            status=400)
        modules = [m for m in (request.data.get('modules') or []) if m in MODULE_KEYS]
        row, _ = RoleAccess.objects.update_or_create(
            role=role, defaults={'modules': modules, 'updated_by': request.user})
        log_audit(request.user, 'role_access.update', entity='RoleAccess', object_id=row.id,
                  summary=f'{row.get_role_display()} — {len(modules)} module(s) granted',
                  details={'modules': modules})
        return Response({'role': role, 'modules': modules})

    def delete(self, request):
        """Put one role back to its shipped defaults."""
        if not request.user.is_super_admin:
            return Response({'detail': 'Only the Super Administrator can change module access.'},
                            status=403)
        role = request.data.get('role') or request.query_params.get('role')
        if role not in dict(Role.choices):
            return Response({'detail': 'That role does not exist.'}, status=400)
        RoleAccess.objects.filter(role=role).delete()
        return Response({'role': role, 'modules': list(DEFAULT_ROLE_MODULES.get(role, []))})


class MyProfileView(APIView):
    """The signed-in user's own details — name, phone, avatar, password."""

    def patch(self, request):
        user = request.user
        d = request.data
        changed = []
        if 'full_name' in d and str(d['full_name']).strip():
            user.full_name = str(d['full_name']).strip(); changed.append('full_name')
        if 'phone' in d:
            user.phone = str(d['phone'] or '').strip(); changed.append('phone')
        if 'avatar' in request.FILES:
            user.avatar = request.FILES['avatar']; changed.append('avatar')
        if changed:
            user.save(update_fields=changed)
        return Response(_user_payload(user))

    def post(self, request):
        """Change my own password — the current one has to check out."""
        user = request.user
        current = request.data.get('current_password') or ''
        new = request.data.get('new_password') or ''
        if not user.check_password(current):
            return Response({'detail': 'That is not your current password.'}, status=400)
        if not new:
            return Response({'detail': 'Enter the new password.'}, status=400)
        try:
            validate_password(new, user=user)
        except DjangoValidationError as e:
            return Response({'detail': ' '.join(e.messages)}, status=400)
        user.set_password(new)
        user.save(update_fields=['password'])
        log_audit(request.user, 'user.password_change', entity='User', object_id=user.id,
                  summary='Changed their own password')
        return Response({'detail': 'Your password has been changed.'})


def _custom_role_payload(r):
    return {
        'id': r.id, 'name': r.name, 'base_role': r.base_role,
        'base_role_label': r.get_base_role_display(), 'description': r.description,
        'modules': r.module_list, 'users': r.users.count(),
    }


class CustomRoleView(APIView):
    """School-defined roles.

    GET  → every custom role (anyone with User management).
    POST → create one (Super Administrator).
    """
    permission_classes = [CanManageUsers]

    def get(self, request):
        return Response([_custom_role_payload(r) for r in CustomRole.objects.all()])

    def post(self, request):
        d = request.data
        name = (d.get('name') or '').strip()
        base = d.get('base_role') or Role.TEACHER
        if not name:
            return Response({'detail': 'Give the role a name.'}, status=400)
        if base not in dict(Role.choices) or base == Role.SUPER_ADMIN:
            return Response({'detail': 'Pick a base role other than Super Administrator.'}, status=400)
        if CustomRole.objects.filter(name__iexact=name).exists():
            return Response({'detail': 'A role with that name already exists.'}, status=400)
        modules = d.get('modules')
        if modules is None:
            modules = RoleAccess.modules_for(base)
        modules = [m for m in modules if m in MODULE_KEYS]
        r = CustomRole.objects.create(name=name, base_role=base,
                                      description=(d.get('description') or '').strip(), modules=modules)
        log_audit(request.user, 'custom_role.create', entity='CustomRole', object_id=r.id,
                  summary=f'Created role {r.name} (based on {r.get_base_role_display()})')
        return Response(_custom_role_payload(r), status=status.HTTP_201_CREATED)


class CustomRoleDetailView(APIView):
    """Edit or delete one custom role (Super Administrator)."""
    permission_classes = [CanManageUsers]

    def patch(self, request, pk):
        r = CustomRole.objects.filter(pk=pk).first()
        if not r:
            return Response({'detail': 'Role not found.'}, status=404)
        d = request.data
        if 'name' in d and str(d['name']).strip():
            name = str(d['name']).strip()
            if CustomRole.objects.filter(name__iexact=name).exclude(pk=pk).exists():
                return Response({'detail': 'A role with that name already exists.'}, status=400)
            r.name = name
        if 'description' in d:
            r.description = str(d['description'] or '').strip()
        if 'modules' in d:
            r.modules = [m for m in (d['modules'] or []) if m in MODULE_KEYS]
        if 'base_role' in d and d['base_role'] != r.base_role:
            if d['base_role'] not in dict(Role.choices) or d['base_role'] == Role.SUPER_ADMIN:
                return Response({'detail': 'Pick a base role other than Super Administrator.'}, status=400)
            r.base_role = d['base_role']
            for u in r.users.all():
                u.role = r.base_role
                u.is_staff = r.base_role in {Role.HEAD, Role.ADMIN}
                u.save(update_fields=['role', 'is_staff'])
        r.save()
        log_audit(request.user, 'custom_role.update', entity='CustomRole', object_id=r.id,
                  summary=f'Updated role {r.name}', details={'modules': r.module_list})
        return Response(_custom_role_payload(r))

    def delete(self, request, pk):
        r = CustomRole.objects.filter(pk=pk).first()
        if not r:
            return Response({'detail': 'Role not found.'}, status=404)
        name = r.name
        r.delete()   # users fall back to their base role
        log_audit(request.user, 'custom_role.delete', entity='CustomRole', object_id=pk,
                  summary=f'Deleted role {name}')
        return Response(status=204)
