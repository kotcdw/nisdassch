from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('enquiries', '0003_enquiry_offer_sent_at_enquiry_screening_date_and_more')]
    operations = [
        migrations.AddField(model_name='enquiry', name='student_email',       field=models.EmailField(blank=True, max_length=254)),
        migrations.AddField(model_name='enquiry', name='student_phone',       field=models.CharField(blank=True, max_length=20)),
        migrations.AddField(model_name='enquiry', name='date_of_birth',       field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='enquiry', name='sex',                 field=models.CharField(blank=True, max_length=10)),
        migrations.AddField(model_name='enquiry', name='current_class',       field=models.CharField(blank=True, max_length=40, help_text='Class the pupil is in now')),
        migrations.AddField(model_name='enquiry', name='previous_school',     field=models.CharField(blank=True, max_length=140)),
        migrations.AddField(model_name='enquiry', name='address_line1',       field=models.CharField(blank=True, max_length=160)),
        migrations.AddField(model_name='enquiry', name='address_line2',       field=models.CharField(blank=True, max_length=160)),
        migrations.AddField(model_name='enquiry', name='town_city',           field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='enquiry', name='region',              field=models.CharField(blank=True, max_length=40, help_text='Ghana region')),
        migrations.AddField(model_name='enquiry', name='ghana_post',          field=models.CharField(blank=True, max_length=20, help_text='GhanaPost GPS digital address')),
        migrations.AddField(model_name='enquiry', name='parent_relationship', field=models.CharField(blank=True, max_length=40)),
        migrations.AddField(model_name='enquiry', name='parent_address_line1',field=models.CharField(blank=True, max_length=160)),
        migrations.AddField(model_name='enquiry', name='parent_town_city',    field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='enquiry', name='parent_region',       field=models.CharField(blank=True, max_length=40)),
        migrations.AddField(model_name='enquiry', name='parent2_name',        field=models.CharField(blank=True, max_length=140)),
        migrations.AddField(model_name='enquiry', name='parent2_relationship',field=models.CharField(blank=True, max_length=40)),
        migrations.AddField(model_name='enquiry', name='parent2_phone',       field=models.CharField(blank=True, max_length=20)),
        migrations.AddField(model_name='enquiry', name='parent2_email',       field=models.EmailField(blank=True, max_length=254)),
    ]
