from django.conf import settings
from django.db import migrations, models
import django.utils.timezone
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0009_data_subject_request'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name='TotpDevice',
            fields=[
                ('id', models.AutoField(primary_key=True, auto_created=True, serialize=False)),
                ('secret', models.CharField(max_length=64, help_text='Base32-encoded TOTP shared secret.')),
                ('confirmed', models.BooleanField(default=False, help_text='True once the user enters a valid code.')),
                ('issuer', models.CharField(max_length=64, default='NISDAS')),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('confirmed_at', models.DateTimeField(blank=True, null=True)),
                ('last_used_at', models.DateTimeField(blank=True, null=True)),
                ('recovery_codes', models.TextField(blank=True, default='', help_text='Comma-separated SHA-256 hashes of unused codes.')),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='totp', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': '2FA device'},
        ),
    ]
