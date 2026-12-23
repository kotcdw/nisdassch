from django.db import models
from django.conf import settings


class Conversation(models.Model):
    title = models.CharField(max_length=200, default='New conversation')
    user  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                              related_name='ai_conversations')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.title


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=20, choices=[('user','User'),('assistant','Assistant'),('system','System')])
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class LessonPlan(models.Model):
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='lesson_plans')
    created_at = models.DateTimeField(auto_now_add=True)
    date = models.DateField(null=True, blank=True)
    class_name = models.CharField(max_length=40)
    subject = models.CharField(max_length=80)
    strand = models.CharField(max_length=120)
    sub_strand = models.CharField(max_length=160, blank=True)
    indicator = models.CharField(max_length=240, blank=True)
    week = models.CharField(max_length=20, blank=True)
    period = models.CharField(max_length=20, blank=True)
    duration = models.CharField(max_length=20, default='60 min')
    core_competencies = models.CharField(max_length=200, blank=True)
    rpk = models.TextField(blank=True, verbose_name='Relevant Previous Knowledge')
    tlms = models.TextField(blank=True, verbose_name='Teaching / Learning Materials')
    phase1 = models.TextField(blank=True, verbose_name='Phase 1 — Introduction')
    phase2 = models.TextField(blank=True, verbose_name='Phase 2 — Main')
    phase3 = models.TextField(blank=True, verbose_name='Phase 3 — Closure')
    assessment = models.TextField(blank=True)
    remarks = models.TextField(blank=True)
    # v2 — variant grouping + provenance (added via migration 0003)
    variant_group = models.CharField(max_length=40, blank=True,
                                     help_text='Shared id across variants generated together.')
    variant_label = models.CharField(max_length=4, blank=True,
                                     help_text='A / B / C when this plan is one of several drafts.')
    source = models.CharField(max_length=20, blank=True, default='template',
                              help_text='"template" (deterministic) or "llm" (provider-generated).')
    model_used = models.CharField(max_length=80, blank=True)
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)

    # ─── Full teaching materials (v3) ───────────────────────────────────
    # Each field is a structured list of blocks the frontend can render as
    # slides / questions / rubric rows etc. Stored as JSON so new material
    # shapes don't need migrations later.
    slides         = models.JSONField(default=list, blank=True,
                                      help_text='List of {title, bullets[], notes} dicts for classroom projection.')
    worksheet      = models.JSONField(default=dict, blank=True,
                                      help_text='{questions:[{q, type, answer, marks}], total_marks}')
    homework       = models.JSONField(default=dict, blank=True,
                                      help_text='{questions:[{q, answer}], due_in_days, instructions}')
    rubric         = models.JSONField(default=list, blank=True,
                                      help_text='List of {level, score_range, descriptor} rows.')
    materials_list = models.JSONField(default=list, blank=True,
                                      help_text='List of {item, purpose, sourcing_hint} for TLMs.')
    local_vocab    = models.JSONField(default=list, blank=True,
                                      help_text='List of {term, twi, ewe, ga} translations of key vocabulary.')
    teacher_script = models.JSONField(default=dict, blank=True,
                                      help_text='{intro:[], main:[], closure:[]} — sample sentences the teacher can read verbatim.')

    # Generation telemetry (for the analytics dashboard)
    generation_seconds = models.FloatField(default=0.0)
    snippets_used      = models.JSONField(default=list, blank=True,
                                          help_text='Slugs of prompt snippets used in this generation.')

    # Edit tracking (in-app material editing)
    last_edited_at = models.DateTimeField(null=True, blank=True)
    edited_by      = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                       on_delete=models.SET_NULL,
                                       related_name='edited_lesson_plans')
    edit_count     = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.class_name} · {self.subject} · {self.strand}'



class TeacherAIProfile(models.Model):
    """A teacher's saved preferences for the SIONAI lesson-note builder."""
    teacher = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name='ai_profile')
    pedagogical_style = models.CharField(max_length=60, blank=True,
                                         help_text='e.g. "inquiry-led", "direct instruction", "mix"')
    favourite_tlms = models.TextField(blank=True,
                                      help_text='TLMs this teacher likes to use, one per line.')
    default_duration = models.CharField(max_length=20, default='60 min')
    preferred_variant_count = models.PositiveSmallIntegerField(
        default=1, help_text='How many drafts to produce when "Generate variants" is clicked.')
    default_preset = models.CharField(max_length=40, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'AI profile · {self.teacher}'


class PromptSnippet(models.Model):
    """Reusable pedagogical tweaks that append to a lesson prompt."""
    SCOPE_CHOICES = [('global', 'Global'), ('subject', 'Subject'), ('level', 'Level')]
    label = models.CharField(max_length=80)
    icon = models.CharField(max_length=40, blank=True, default='fa-wand-magic-sparkles')
    scope = models.CharField(max_length=20, choices=SCOPE_CHOICES, default='global')
    subject = models.CharField(max_length=80, blank=True)
    level = models.CharField(max_length=20, blank=True)
    body = models.TextField(help_text='The pedagogical instruction to append to the generation prompt.')
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'label']

    def __str__(self):
        return self.label


# ─── LessonPlan v2: variant grouping + source tracking ───
# Added via migration 0002_ai_v2.
