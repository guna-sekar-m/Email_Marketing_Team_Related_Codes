"""
Models for Scholar Scraper application.
"""

from django.db import models
from django.utils import timezone

class ScrapingTask(models.Model):
    """Model to track scraping tasks"""
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    
    topic = models.CharField(max_length=500)
    min_citations = models.IntegerField(default=0)
    max_citations = models.IntegerField(default=20000)
    max_profiles = models.IntegerField(default=10)
    max_articles = models.IntegerField(default=4)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    result_file = models.FileField(upload_to='results/', null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)
    total_profiles_found = models.IntegerField(default=0)
    emails_extracted = models.IntegerField(default=0)
    progress = models.IntegerField(default=0)  # 0 to 100
    completed_profiles = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.topic} - {self.status}"


class ScrapingLog(models.Model):
    """Model to store live logs for real-time display"""
    
    task = models.ForeignKey(ScrapingTask, on_delete=models.CASCADE, related_name='logs')
    message = models.TextField()
    log_type = models.CharField(max_length=20, default='info')  # info, success, error, warning
    created_at = models.DateTimeField(default=timezone.now)
    
    class Meta:
        ordering = ['created_at']
    
    def __str__(self):
        return f"{self.task.id} - {self.log_type} - {self.created_at}"
