from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('ai_assistant', '0005_lessonplan_materials'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='lessonplan',
            name='last_edited_at',
            field=models.DateTimeField(null=True, blank=True),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='edited_by',
            field=models.ForeignKey(
                null=True, blank=True,
                on_delete=models.SET_NULL,
                related_name='edited_lesson_plans',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='edit_count',
            field=models.PositiveIntegerField(default=0),
        ),
    ]
