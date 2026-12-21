from django.contrib import admin
from .models import Conversation, Message, LessonPlan, TeacherAIProfile, PromptSnippet


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'title', 'created_at')
    search_fields = ('title', 'user__email')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'conversation', 'role', 'created_at')
    list_filter = ('role',)


@admin.register(LessonPlan)
class LessonPlanAdmin(admin.ModelAdmin):
    list_display = ('id', 'teacher', 'class_name', 'subject', 'strand', 'date', 'source', 'variant_label')
    list_filter = ('source', 'subject', 'variant_label')
    search_fields = ('class_name', 'subject', 'strand', 'teacher__email')


@admin.register(TeacherAIProfile)
class TeacherAIProfileAdmin(admin.ModelAdmin):
    list_display = ('teacher', 'pedagogical_style', 'default_duration', 'preferred_variant_count', 'updated_at')
    search_fields = ('teacher__email',)


@admin.register(PromptSnippet)
class PromptSnippetAdmin(admin.ModelAdmin):
    list_display = ('label', 'scope', 'subject', 'level', 'is_active', 'sort_order')
    list_filter = ('scope', 'is_active', 'subject')
    search_fields = ('label', 'body')
