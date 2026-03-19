# Production Deployment Guide

## 🚀 Deploying to Production

This guide covers deploying the Google Scholar Email Scraper to a production environment.

## Prerequisites

- Ubuntu 20.04+ server
- Python 3.8+
- Nginx
- Supervisor
- Redis
- Domain name (optional but recommended)

## Installation Steps

### 1. Update System

```bash
sudo apt-get update
sudo apt-get upgrade -y
```

### 2. Install Dependencies

```bash
# Python and pip
sudo apt-get install python3 python3-pip python3-venv -y

# Redis
sudo apt-get install redis-server -y
sudo systemctl enable redis-server
sudo systemctl start redis-server

# Nginx
sudo apt-get install nginx -y
sudo systemctl enable nginx

# Supervisor
sudo apt-get install supervisor -y
sudo systemctl enable supervisor

# Chrome for Selenium
wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo apt install ./google-chrome-stable_current_amd64.deb -y

# Tesseract OCR (optional)
sudo apt-get install tesseract-ocr poppler-utils -y
```

### 3. Setup Application

```bash
# Create app directory
sudo mkdir -p /var/www/scholar_scraper
cd /var/www/scholar_scraper

# Clone/copy your application files here
# chown to your user
sudo chown -R $USER:$USER /var/www/scholar_scraper

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
pip install gunicorn
```

### 4. Configure Django Settings

Edit `config/settings.py`:

```python
DEBUG = False
ALLOWED_HOSTS = ['your-domain.com', 'www.your-domain.com', 'your-server-ip']

# Security settings
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

# Static and media files
STATIC_ROOT = '/var/www/scholar_scraper/staticfiles'
MEDIA_ROOT = '/var/www/scholar_scraper/media'
```

### 5. Collect Static Files

```bash
python manage.py collectstatic --noinput
python manage.py migrate
```

### 6. Create Supervisor Configuration

Create `/etc/supervisor/conf.d/scholar_scraper.conf`:

```ini
[program:scholar_scraper_daphne]
directory=/var/www/scholar_scraper
command=/var/www/scholar_scraper/venv/bin/daphne -u /run/daphne/daphne.sock config.asgi:application
user=www-data
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/var/log/scholar_scraper/daphne.log
stderr_logfile=/var/log/scholar_scraper/daphne_error.log
```

Create log directory:
```bash
sudo mkdir -p /var/log/scholar_scraper
sudo mkdir -p /run/daphne
sudo chown -R www-data:www-data /var/log/scholar_scraper
sudo chown -R www-data:www-data /run/daphne
```

### 7. Configure Nginx

Create `/etc/nginx/sites-available/scholar_scraper`:

```nginx
upstream django {
    server unix:/run/daphne/daphne.sock;
}

server {
    listen 80;
    server_name your-domain.com www.your-domain.com;
    
    client_max_body_size 100M;
    
    location /static/ {
        alias /var/www/scholar_scraper/staticfiles/;
    }
    
    location /media/ {
        alias /var/www/scholar_scraper/media/;
    }
    
    location /ws/ {
        proxy_pass http://django;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_redirect off;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Host $server_name;
    }
    
    location / {
        proxy_pass http://django;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Enable site:
```bash
sudo ln -s /etc/nginx/sites-available/scholar_scraper /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 8. SSL Certificate (Recommended)

```bash
sudo apt-get install certbot python3-certbot-nginx -y
sudo certbot --nginx -d your-domain.com -d www.your-domain.com
```

### 9. Start Services

```bash
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start scholar_scraper_daphne
sudo supervisorctl status
```

## Redis Configuration for Production

Edit `/etc/redis/redis.conf`:

```conf
# Bind to localhost only for security
bind 127.0.0.1 ::1

# Set password (optional but recommended)
requirepass your_redis_password

# Persistence
save 900 1
save 300 10
save 60 10000
```

Update Django settings to use password:
```python
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            "hosts": [('127.0.0.1', 6379)],
            "password": "your_redis_password",
        },
    },
}
```

Restart Redis:
```bash
sudo systemctl restart redis-server
```

## Monitoring

### View Logs

```bash
# Application logs
sudo tail -f /var/log/scholar_scraper/daphne.log

# Nginx logs
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log

# Supervisor logs
sudo supervisorctl tail -f scholar_scraper_daphne
```

### Monitor Services

```bash
# Check supervisor status
sudo supervisorctl status

# Check nginx status
sudo systemctl status nginx

# Check redis status
sudo systemctl status redis-server
```

## Backup Strategy

### Database Backup

```bash
# Create backup script
cat > /var/www/scholar_scraper/backup.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/var/backups/scholar_scraper"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR
cp /var/www/scholar_scraper/db.sqlite3 $BACKUP_DIR/db_$DATE.sqlite3
find $BACKUP_DIR -name "db_*.sqlite3" -mtime +7 -delete
EOF

chmod +x /var/www/scholar_scraper/backup.sh

# Add to crontab (daily at 2 AM)
(crontab -l 2>/dev/null; echo "0 2 * * * /var/www/scholar_scraper/backup.sh") | crontab -
```

### Media Files Backup

```bash
# Backup media files weekly
cat > /var/www/scholar_scraper/backup_media.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/var/backups/scholar_scraper"
DATE=$(date +%Y%m%d)

tar -czf $BACKUP_DIR/media_$DATE.tar.gz /var/www/scholar_scraper/media/
find $BACKUP_DIR -name "media_*.tar.gz" -mtime +30 -delete
EOF

chmod +x /var/www/scholar_scraper/backup_media.sh

# Add to crontab (weekly on Sunday at 3 AM)
(crontab -l 2>/dev/null; echo "0 3 * * 0 /var/www/scholar_scraper/backup_media.sh") | crontab -
```

## Security Best Practices

1. **Use environment variables for secrets**:
   ```bash
   pip install python-decouple
   ```
   
   Then in settings.py:
   ```python
   from decouple import config
   SECRET_KEY = config('SECRET_KEY')
   ```

2. **Setup firewall**:
   ```bash
   sudo ufw allow 22/tcp    # SSH
   sudo ufw allow 80/tcp    # HTTP
   sudo ufw allow 443/tcp   # HTTPS
   sudo ufw enable
   ```

3. **Regular updates**:
   ```bash
   sudo apt-get update && sudo apt-get upgrade -y
   ```

4. **Limit scraping rate** to avoid being blocked by Google Scholar

5. **Use fail2ban** to prevent brute force attacks:
   ```bash
   sudo apt-get install fail2ban -y
   sudo systemctl enable fail2ban
   ```

## Performance Optimization

### Database

For production, consider using PostgreSQL:

```bash
sudo apt-get install postgresql postgresql-contrib -y
pip install psycopg2-binary
```

Update settings.py:
```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'scholar_scraper',
        'USER': 'scholar_user',
        'PASSWORD': 'your_password',
        'HOST': 'localhost',
        'PORT': '5432',
    }
}
```

### Redis Optimization

```conf
# In /etc/redis/redis.conf
maxmemory 256mb
maxmemory-policy allkeys-lru
```

## Troubleshooting

### Service won't start

```bash
# Check logs
sudo supervisorctl tail -f scholar_scraper_daphne stderr

# Manually test
cd /var/www/scholar_scraper
source venv/bin/activate
daphne config.asgi:application
```

### WebSocket not connecting

- Check Nginx WebSocket configuration
- Verify Redis is running
- Check firewall rules
- Ensure SSL certificate is valid (if using HTTPS)

### Permission errors

```bash
# Fix ownership
sudo chown -R www-data:www-data /var/www/scholar_scraper
sudo chmod -R 755 /var/www/scholar_scraper
```

## Updating the Application

```bash
cd /var/www/scholar_scraper
source venv/bin/activate

# Pull updates
git pull

# Install new dependencies
pip install -r requirements.txt

# Run migrations
python manage.py migrate

# Collect static files
python manage.py collectstatic --noinput

# Restart services
sudo supervisorctl restart scholar_scraper_daphne
```

## Monitoring Tools (Optional)

Consider using:
- **New Relic** for application monitoring
- **Sentry** for error tracking
- **Prometheus + Grafana** for metrics
- **Uptime Robot** for uptime monitoring

## Support

For production issues:
1. Check application logs
2. Verify all services are running
3. Test Redis connection
4. Check Nginx configuration
5. Review security settings
