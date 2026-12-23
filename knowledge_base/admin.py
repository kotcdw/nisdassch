from django.contrib import admin
from .models import Source, Document, Chunk


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'audience', 'weight', 'is_active', 'last_synced_at')
    list_filter = ('audience', 'is_active')
    search_fields = ('name', 'slug', 'description')


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('title', 'source', 'level', 'subject', 'language', 'fetched_at')
    list_filter = ('source', 'level', 'subject', 'language')
    search_fields = ('title', 'url')


@admin.register(Chunk)
class ChunkAdmin(admin.ModelAdmin):
    list_display = ('document', 'ordinal', 'token_count')
    list_filter = ('document__source',)
    search_fields = ('text',)
    readonly_fields = ('document', 'ordinal', 'token_count', 'text')
