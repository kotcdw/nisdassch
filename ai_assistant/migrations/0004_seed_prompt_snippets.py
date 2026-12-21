from django.db import migrations


SNIPPETS = [
    {'label': '+ Differentiation', 'icon': 'fa-user-group',
     'body': 'Add a differentiation paragraph: name concrete adjustments for struggling pupils, on-level pupils, and advanced pupils.'},
    {'label': '+ Formative check', 'icon': 'fa-clipboard-question',
     'body': 'Add a mid-lesson formative check: a 2-minute activity where every pupil shows their understanding (thumbs, mini-whiteboard, pair-share).'},
    {'label': '+ Ghanaian context', 'icon': 'fa-earth-africa',
     'body': 'Localise examples to Ghana: use Ghanaian names (Kofi, Ama, Yaw, Akosua), Ghanaian places (Osu, Kumasi, Volta), prices in GHS, local foods (banku, fufu, waakye) and the trotro.'},
    {'label': '+ Simplify language', 'icon': 'fa-feather',
     'body': 'Rewrite instructions at a lower reading age — short sentences, common words, one idea per sentence.'},
    {'label': '+ SEN-friendly', 'icon': 'fa-hand-holding-heart',
     'body': 'Add accommodations for pupils with special educational needs: visual supports, scaffolded steps, extended time, peer buddy.'},
    {'label': '+ Twi translations', 'icon': 'fa-language',
     'body': 'Where a key term is introduced, add the Twi word in brackets so bilingual pupils have an anchor.'},
    {'label': '+ Real-life link', 'icon': 'fa-handshake-angle',
     'body': 'Add a closing activity linking the lesson to a real-world situation pupils will meet this week at home or in the community.'},
    {'label': '+ Christian values', 'icon': 'fa-cross',
     'body': 'Weave in an Adventist/SDA faith anchor appropriate to the topic: a short verse, a devotional reflection, or a values question.'},
]


def seed(apps, schema_editor):
    PromptSnippet = apps.get_model('ai_assistant', 'PromptSnippet')
    for i, s in enumerate(SNIPPETS):
        PromptSnippet.objects.get_or_create(
            label=s['label'],
            defaults={'icon': s['icon'], 'body': s['body'], 'scope': 'global', 'sort_order': i},
        )


def unseed(apps, schema_editor):
    PromptSnippet = apps.get_model('ai_assistant', 'PromptSnippet')
    PromptSnippet.objects.filter(label__in=[s['label'] for s in SNIPPETS]).delete()


class Migration(migrations.Migration):
    dependencies = [('ai_assistant', '0003_ai_v2')]
    operations = [migrations.RunPython(seed, unseed)]
