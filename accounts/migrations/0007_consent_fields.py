from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_grant_finance_module'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='privacy_accepted_at',
            field=models.DateTimeField(blank=True, null=True,
                help_text='When the user accepted the privacy notice + terms. Null until they do.'),
        ),
        migrations.AddField(
            model_name='user',
            name='privacy_accepted_version',
            field=models.CharField(blank=True, default='', max_length=20,
                help_text='Version of the policy they accepted (e.g. 2026-12).'),
        ),
        migrations.AddField(
            model_name='user',
            name='must_change_password',
            field=models.BooleanField(default=False,
                help_text='Force the user to change their password at next sign-in (e.g. after admin reset).'),
        ),
    ]
