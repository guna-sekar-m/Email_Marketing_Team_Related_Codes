"""
URL patterns for scraper app
"""

from django.urls import path
from . import views

app_name = 'scraper'

urlpatterns = [
    path('', views.index, name='index'),
    path('start/', views.start_scraping, name='start_scraping'),
    path('task/<int:task_id>/status/', views.task_status, name='task_status'),
    path('task/<int:task_id>/download/', views.download_result, name='download_result'),
    path('task/<int:task_id>/stop/', views.stop_scraping, name='stop_scraping'),
    path('task/<int:task_id>/logs/', views.task_logs, name='task_logs'),
]
