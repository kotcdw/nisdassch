from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [('accounts', '0008_canteen_module_grant')]
    operations = [
        migrations.CreateModel(
            name='DataSubjectRequest',
            fields=[
                ('id', models.AutoField(primary_key=True, auto_created=True, serialize=False)),
                ('kind', models.CharField(max_length=20, choices=[
                    ('access','Right of access'),('correction','Right of correction'),
                    ('deletion','Right of deletion'),('objection','Right to object'),
                    ('withdraw','Withdraw consent'),
                ])),
                ('full_name', models.CharField(max_length=160)),
                ('relation', models.CharField(max_length=120, blank=True)),
                ('email', models.EmailField(blank=True, max_length=254)),
                ('phone', models.CharField(max_length=24, blank=True)),
                ('detail', models.TextField(blank=True, max_length=2000)),
                ('received_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('source_ip', models.GenericIPAddressField(blank=True, null=True)),
                ('status', models.CharField(max_length=16, default='new', choices=[
                    ('new','New'),('in_progress','In progress'),('resolved','Resolved'),('rejected','Rejected'),
                ])),
                ('notes', models.TextField(blank=True, help_text='Internal notes by the DPO about how this request was handled.')),
                ('responded_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={
                'verbose_name': 'Data-subject request',
                'verbose_name_plural': 'Data-subject requests',
                'ordering': ['-received_at'],
                'indexes': [models.Index(fields=['status','-received_at'], name='accounts_dsr_status_recv_idx')],
            },
        ),
    ]
