"""Grant 'canteen' module to roles that have 'finance' and keep Reports
module membership the way the Super Admin set it.

This runs once after settings are deployed. Existing RoleAccess rows for
Head / Admin / Bursar get 'canteen' added when they already have 'finance'
so nothing breaks for those roles at first run. Custom roles are untouched.
"""
from django.db import migrations


def grant_canteen(apps, schema_editor):
    RoleAccess = apps.get_model('accounts', 'RoleAccess')
    for ra in RoleAccess.objects.all():
        mods = list(ra.modules or [])
        if 'finance' in mods and 'canteen' not in mods:
            mods.append('canteen')
            ra.modules = mods
            ra.save(update_fields=['modules'])


def revoke_canteen(apps, schema_editor):
    RoleAccess = apps.get_model('accounts', 'RoleAccess')
    for ra in RoleAccess.objects.all():
        mods = list(ra.modules or [])
        if 'canteen' in mods:
            mods.remove('canteen')
            ra.modules = mods
            ra.save(update_fields=['modules'])


class Migration(migrations.Migration):
    dependencies = [('accounts', '0007_consent_fields')]
    operations = [migrations.RunPython(grant_canteen, revoke_canteen)]
