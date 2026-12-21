from django.db import migrations, models
import django.utils.timezone
import news.alert_subscribers


class Migration(migrations.Migration):
    dependencies = [('news', '0002_alter_announcement_visibility')]
    operations = [
        migrations.CreateModel(
            name='AlertSubscriber',
            fields=[
                ('id', models.AutoField(primary_key=True, auto_created=True, serialize=False)),
                ('phone', models.CharField(max_length=24, unique=True, db_index=True, help_text='E.164 format (+233…)')),
                ('label', models.CharField(max_length=80, blank=True, help_text='Optional name or label the subscriber supplied.')),
                ('is_verified', models.BooleanField(default=False)),
                ('is_active', models.BooleanField(default=True)),
                ('opt_out_token', models.CharField(max_length=48, default=news.alert_subscribers._new_token, unique=True, db_index=True)),
                ('subscribed_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('verified_at', models.DateTimeField(blank=True, null=True)),
                ('unsubscribed_at', models.DateTimeField(blank=True, null=True)),
                ('last_sent_at', models.DateTimeField(blank=True, null=True)),
                ('source_ip', models.GenericIPAddressField(blank=True, null=True)),
            ],
            options={
                'verbose_name': 'Alert subscriber',
                'verbose_name_plural': 'Alert subscribers',
                'ordering': ['-subscribed_at'],
            },
        ),
    ]
