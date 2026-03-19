"""
Admin configuration for scraper models
"""

from django.contrib import admin
from .models import ScrapingTask, ScrapingLog


@admin.register(ScrapingTask)
class ScrapingTaskAdmin(admin.ModelAdmin):
    """Admin for scraping tasks"""
    
    list_display = ['id', 'topic', 'status', 'min_citations', 'max_citations', 
                    'total_profiles_found', 'emails_extracted', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['topic']
    readonly_fields = ['created_at', 'completed_at']
    
    fieldsets = (
        ('Task Information', {
            'fields': ('topic', 'status', 'error_message')
        }),
        ('Search Parameters', {
            'fields': ('min_citations', 'max_citations', 'max_profiles', 'max_articles')
        }),
        ('Results', {
            'fields': ('total_profiles_found', 'emails_extracted', 'result_file')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'completed_at')
        }),
    )


@admin.register(ScrapingLog)
class ScrapingLogAdmin(admin.ModelAdmin):
    """Admin for scraping logs"""
    
    list_display = ['id', 'task', 'log_type', 'message_preview', 'created_at']
    list_filter = ['log_type', 'created_at']
    search_fields = ['message']
    readonly_fields = ['created_at']
    
    def message_preview(self, obj):
        return obj.message[:100] + '...' if len(obj.message) > 100 else obj.message
    message_preview.short_description = 'Message'
