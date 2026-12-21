from django.db import migrations

DEFAULTS = {
    'conduct': ['Very good', 'Good', 'Satisfactory', 'Respectful and well behaved', 'Needs to improve',
                'Obedient and polite', 'Often distracts others in class'],
    'attitude': ['Hardworking', 'Punctual and regular', 'Cooperates well with others', 'Shows initiative',
                 'Easily distracted', 'Needs encouragement', 'Takes responsibility for own work'],
    'interest': ['Reading', 'Sports', 'Music and drama', 'Art and craft', 'Science and ICT', 'Debating',
                 'Football', 'Cultural activities'],
    'class_teacher': ['An excellent performance. Keep it up.', 'A good result. Aim higher next term.',
                      'Can do better with more effort.', 'Must work harder, especially in weak subjects.',
                      'Shows steady improvement. Well done.', 'Should pay more attention in class.'],
    'head_teacher': ['Excellent work. Keep it up.', 'Good performance. Promoted.', 'Satisfactory. Work harder.',
                     'More effort needed next term.', 'Promoted on trial.', 'Repeat the class.'],
}


def seed(apps, schema_editor):
    CommentTemplate = apps.get_model('results', 'CommentTemplate')
    for cat, texts in DEFAULTS.items():
        for text in texts:
            CommentTemplate.objects.get_or_create(category=cat, text=text)


class Migration(migrations.Migration):
    dependencies = [('results', '0003_commenttemplate')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
