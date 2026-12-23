from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ai_assistant', '0004_seed_prompt_snippets'),
    ]

    operations = [
        migrations.AddField(
            model_name='lessonplan',
            name='slides',
            field=models.JSONField(blank=True, default=list,
                help_text='List of {title, bullets[], notes} dicts for classroom projection.'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='worksheet',
            field=models.JSONField(blank=True, default=dict,
                help_text='{questions:[{q, type, answer, marks}], total_marks}'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='homework',
            field=models.JSONField(blank=True, default=dict,
                help_text='{questions:[{q, answer}], due_in_days, instructions}'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='rubric',
            field=models.JSONField(blank=True, default=list,
                help_text='List of {level, score_range, descriptor} rows.'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='materials_list',
            field=models.JSONField(blank=True, default=list,
                help_text='List of {item, purpose, sourcing_hint} for TLMs.'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='local_vocab',
            field=models.JSONField(blank=True, default=list,
                help_text='List of {term, twi, ewe, ga} translations of key vocabulary.'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='teacher_script',
            field=models.JSONField(blank=True, default=dict,
                help_text='{intro:[], main:[], closure:[]} — sample sentences the teacher can read verbatim.'),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='generation_seconds',
            field=models.FloatField(default=0.0),
        ),
        migrations.AddField(
            model_name='lessonplan',
            name='snippets_used',
            field=models.JSONField(blank=True, default=list,
                help_text='Slugs of prompt snippets used in this generation.'),
        ),
    ]
