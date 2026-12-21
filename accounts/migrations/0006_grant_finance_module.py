"""Give the new Accounts module to every saved role grant that already has Fees & billing.

Roles that were never customised read DEFAULT_ROLE_MODULES, which already
lists it; this only updates roles the Super Administrator has saved.
"""
from django.db import migrations


def forwards(apps, schema_editor):
    RoleAccess = apps.get_model('accounts', 'RoleAccess')
    for row in RoleAccess.objects.all():
        mods = list(row.modules or [])
        if 'billing' in mods and 'finance' not in mods and row.role in ('head', 'admin', 'bursar'):
            mods.insert(mods.index('billing') + 1, 'finance')
            row.modules = mods
            row.save(update_fields=['modules'])


class Migration(migrations.Migration):
    dependencies = [('accounts', '0005_customrole_user_custom_role')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
