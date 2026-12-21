from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('ai_assistant', '0002_lessonplan'),
    ]

    operations = [
        migrations.AddField(
            model_name='lessonplan',
            name='variant_group',
            field=models.CharField(blank=True, help_text='Shared id across variants generated together.', max_length=40),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='variant_label',
            field=models.CharField(blank=True, help_text='A / B / C when this plan is one of several drafts.', max_length=4),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='source',
            field=models.CharField(blank=True, default='template',
                                   help_text='"template" (deterministic) or "llm" (provider-generated).', max_length=20),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='model_used',
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='prompt_tokens',
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='completion_tokens',
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.CreateModel(
            name='TeacherAIProfile',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('pedagogical_style', models.CharField(blank=True, help_text='e.g. "inquiry-led", "direct instruction", "mix"', max_length=60)),
                ('favourite_tlms', models.TextField(blank=True, help_text='TLMs this teacher likes to use, one per line.')),
                ('default_duration', models.CharField(default='60 min', max_length=20)),
                ('preferred_variant_count', models.PositiveSmallIntegerField(default=1,
                    help_text='How many drafts to produce when "Generate variants" is clicked.')),
                ('default_preset', models.CharField(blank=True, max_length=40)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('teacher', models.OneToOneField(on_delete=models.CASCADE, related_name='ai_profile',
                                                 to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='PromptSnippet',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('label', models.CharField(max_length=80)),
                ('icon', models.CharField(blank=True, default='fa-wand-magic-sparkles', max_length=40)),
                ('scope', models.CharField(choices=[('global', 'Global'), ('subject', 'Subject'), ('level', 'Level')],
                                           default='global', max_length=20)),
                ('subject', models.CharField(blank=True, max_length=80)),
                ('level', models.CharField(blank=True, max_length=20)),
                ('body', models.TextField(help_text='The pedagogical instruction to append to the generation prompt.')),
                ('is_active', models.BooleanField(default=True)),
                ('sort_order', models.PositiveSmallIntegerField(default=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['sort_order', 'label']},
        ),
    ]
