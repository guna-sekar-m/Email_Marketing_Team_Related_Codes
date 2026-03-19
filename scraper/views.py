"""
Views for Scholar Scraper application
"""

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse, FileResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils import timezone
import json
import threading
import os

from .models import ScrapingTask, ScrapingLog
from .scraper_engine import DjangoGoogleScholarScraper

# Store active scraper instances keyed by task_id
active_scrapers = {}


def index(request):
    """Main page with scraper form"""
    recent_tasks = ScrapingTask.objects.all()[:10]
    return render(request, 'scraper/index.html', {
        'recent_tasks': recent_tasks
    })


@csrf_exempt
@require_http_methods(["POST"])
def start_scraping(request):
    """Start a new scraping task"""
    try:
        data = json.loads(request.body)
        
        topic = data.get('topic', '')
        min_citations = int(data.get('min_citations', 0))
        max_citations = int(data.get('max_citations', 20000))
        max_profiles = int(data.get('max_profiles', 10))
        max_articles = int(data.get('max_articles', 4))
        
        if not topic:
            return JsonResponse({'error': 'Topic is required'}, status=400)
        
        # Create task
        task = ScrapingTask.objects.create(
            topic=topic,
            min_citations=min_citations,
            max_citations=max_citations,
            max_profiles=max_profiles,
            max_articles=max_articles,
            status='pending'
        )
        
        # Start scraping in background thread
        thread = threading.Thread(target=run_scraper, args=(task.id,))
        thread.daemon = True
        thread.start()
        
        return JsonResponse({
            'success': True,
            'task_id': task.id,
            'message': 'Scraping task started'
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def run_scraper(task_id):
    """Run the scraper in background"""
    try:
        task = ScrapingTask.objects.get(id=task_id)
        task.status = 'running'
        task.save()
        
        # Create scraper instance
        scraper = DjangoGoogleScholarScraper(
            task_id=task_id,
            topic=task.topic,
            max_profiles=task.max_profiles,
            min_citations=task.min_citations,
            max_citations=task.max_citations,
            max_articles=task.max_articles,
            target_years=['2023', '2024', '2025', "2026"],
            verify_emails=True,
            check_smtp=False
        )
        
        # Store for possible stop request
        active_scrapers[task_id] = scraper
        
        try:
            result_file = scraper.run()
        finally:
            # Remove from active instances
            if task_id in active_scrapers:
                del active_scrapers[task_id]
        
        # Final refresh to get stats from DB (updated by scraper.run via LiveLogger)
        task.refresh_from_db()
        task.status = 'completed'
        task.completed_at = timezone.now()
        task.progress = 100
        
        # Check if file exists in media/ folder
        if result_file:
            path_for_check = os.path.join('media', result_file)
            if os.path.exists(path_for_check):
                task.result_file = result_file
        
        task.save()
        
    except Exception as e:
        task = ScrapingTask.objects.get(id=task_id)
        task.status = 'failed'
        task.error_message = str(e)
        task.completed_at = timezone.now()
        task.save()


def task_status(request, task_id):
    """Get task status"""
    try:
        task = get_object_or_404(ScrapingTask, id=task_id)
        
        return JsonResponse({
            'task_id': task.id,
            'status': task.status,
            'topic': task.topic,
            'total_profiles_found': task.total_profiles_found,
            'emails_extracted': task.emails_extracted,
            'completed_profiles': task.completed_profiles,
            'progress': task.progress,
            'created_at': task.created_at.isoformat(),
            'completed_at': task.completed_at.isoformat() if task.completed_at else None,
            'has_result_file': bool(task.result_file),
            'error_message': task.error_message
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def download_result(request, task_id):
    """Download result file"""
    try:
        task = get_object_or_404(ScrapingTask, id=task_id)
        
        if not task.result_file:
            raise Http404("Result file not found")
        
        file_path = task.result_file.path if hasattr(task.result_file, 'path') else task.result_file
        
        if isinstance(file_path, str) and os.path.exists(file_path):
            response = FileResponse(open(file_path, 'rb'))
            response['Content-Disposition'] = f'attachment; filename="scholar_emails_{task_id}.xlsx"'
            return response
        else:
            raise Http404("Result file not found on disk")
            
    except Exception as e:
        raise Http404(f"Error downloading file: {str(e)}")


@csrf_exempt
@require_http_methods(["POST"])
def stop_scraping(request, task_id):
    """Signal a scraping task to stop"""
    if task_id in active_scrapers:
        scraper = active_scrapers[task_id]
        scraper.stop_event.set()
        return JsonResponse({'success': True, 'message': 'Stop signal sent'})
    
    # Check if task is already stopped/failed/completed in DB
    task = get_object_or_404(ScrapingTask, id=task_id)
    if task.status == 'running':
        task.status = 'failed'
        task.error_message = 'Stopped by user'
        task.save()
        return JsonResponse({'success': True, 'message': 'Task status updated to stopped'})
        
    return JsonResponse({'error': 'No active task found to stop'}, status=404)


def task_logs(request, task_id):
    """Get task logs"""
    try:
        task = get_object_or_404(ScrapingTask, id=task_id)
        logs = task.logs.all().order_by('created_at')
        
        return JsonResponse({
            'logs': [
                {
                    'message': log.message,
                    'log_type': log.log_type,
                    'created_at': log.created_at.isoformat()
                }
                for log in logs
            ]
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
