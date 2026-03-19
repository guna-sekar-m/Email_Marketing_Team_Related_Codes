# 🎓 Google Scholar Email Scraper - Complete Django Application

## 📋 Project Overview

This is a **complete, production-ready Django application** that scrapes email addresses from Google Scholar profiles with advanced features including:

### ✨ Key Improvements Over Original Script

| Feature | Original Script | Django Application |
|---------|----------------|-------------------|
| **Citation Filtering** | Max only | ✅ Min-Max Range |
| **User Interface** | Terminal only | ✅ Professional Web UI |
| **Live Logs** | Terminal output | ✅ Real-time WebSocket Streaming |
| **Progress Tracking** | None | ✅ Live Statistics Dashboard |
| **Download** | Auto-save | ✅ On-demand Download Button |
| **Multiple Tasks** | One at a time | ✅ Track Multiple Tasks |
| **Admin Panel** | None | ✅ Full Django Admin |
| **API** | None | ✅ RESTful Endpoints |

## 🎯 What's Included

### 📁 Project Structure

```
scholar_scraper_django/
│
├── 📄 README.md              # Comprehensive documentation
├── 📄 QUICK_START.md         # 5-minute setup guide
├── 📄 DEPLOYMENT.md          # Production deployment guide
├── 📄 requirements.txt       # Python dependencies
├── 📄 manage.py              # Django management script
├── 🚀 start.sh              # Linux/Mac startup script
├── 🚀 start.bat             # Windows startup script
├── 📄 .gitignore            # Git ignore rules
├── 📄 .env.example          # Environment variables template
│
├── config/                   # Django configuration
│   ├── settings.py          # Main settings with WebSocket support
│   ├── urls.py              # URL routing
│   ├── asgi.py              # ASGI for WebSocket
│   └── wsgi.py              # WSGI for production
│
├── scraper/                  # Main application
│   ├── models.py            # Database models (Task, Log)
│   ├── views.py             # HTTP request handlers
│   ├── urls.py              # App URL patterns
│   ├── consumers.py         # WebSocket consumers
│   ├── routing.py           # WebSocket routing
│   ├── scraper_engine.py    # Core scraping logic (adapted)
│   ├── admin.py             # Django admin config
│   ├── apps.py              # App configuration
│   ├── migrations/          # Database migrations
│   └── templates/
│       └── scraper/
│           └── index.html   # Professional frontend
│
└── media/                    # Generated files
    └── results/             # Excel output files
```

## 🚀 Quick Start (3 Steps)

### 1️⃣ Install Redis

**Ubuntu/Debian:**
```bash
sudo apt-get install redis-server
sudo service redis-server start
```

**macOS:**
```bash
brew install redis
brew services start redis
```

### 2️⃣ Run Startup Script

**Linux/Mac:**
```bash
chmod +x start.sh
./start.sh
```

**Windows:**
```cmd
start.bat
```

### 3️⃣ Open Browser

```
http://localhost:8000
```

**That's it! You're ready to scrape! 🎉**

## 🎨 Features Breakdown

### 1. Citation Range Filtering

**New Capability:** Filter by MIN and MAX citations

```
Use Cases:
├── Emerging Researchers: Min=0, Max=500
├── Mid-Career Scholars: Min=500, Max=5000
└── Established Experts: Min=5000, Max=50000
```

### 2. Real-Time Live Logs

**WebSocket Technology:** See logs as they happen

```
Features:
├── Color-coded messages (info, success, error, warning)
├── Auto-scrolling terminal view
├── No page refresh needed
└── Connection status indicator
```

### 3. Professional Frontend

**Tailwind CSS Design:** Modern, responsive UI

```
Components:
├── Search Configuration Form
├── Live Statistics Dashboard
├── Real-Time Log Terminal
├── Download Results Section
└── Recent Tasks History
```

### 4. Download System

**On-Demand Downloads:** Get results when ready

```
Process:
1. Scraping completes
2. Download button appears
3. Click to download Excel file
4. Files accessible via admin panel
```

## 🔧 Technical Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | Django 5.0 |
| **WebSocket** | Django Channels + Redis |
| **Frontend** | HTML5, Tailwind CSS, JavaScript |
| **Database** | SQLite (dev), PostgreSQL (prod) |
| **Scraping** | Selenium WebDriver |
| **PDF Parsing** | PyPDF2, pdfplumber, OCR |
| **Export** | Pandas, openpyxl |
| **Server** | Daphne (ASGI) |

## 📊 Database Models

### ScrapingTask Model
```python
Fields:
├── topic              # Research topic
├── min_citations      # NEW: Minimum citations
├── max_citations      # Maximum citations
├── max_profiles       # Number of profiles to process
├── max_articles       # Articles per profile
├── status             # pending/running/completed/failed
├── result_file        # Excel file path
├── total_profiles_found    # Statistics
├── emails_extracted        # Statistics
├── created_at / completed_at
└── error_message
```

### ScrapingLog Model
```python
Fields:
├── task               # Foreign key to ScrapingTask
├── message            # Log message
├── log_type           # info/success/error/warning
└── created_at
```

## 🌐 API Endpoints

### Web Interface
- `GET /` - Main scraper interface

### REST API
- `POST /start/` - Start new scraping task
  ```json
  {
    "topic": "Machine Learning",
    "min_citations": 100,
    "max_citations": 5000,
    "max_profiles": 20,
    "max_articles": 4
  }
  ```

- `GET /task/<id>/status/` - Get task status
- `GET /task/<id>/download/` - Download results
- `GET /task/<id>/logs/` - Get task logs

### WebSocket
- `ws://localhost:8000/ws/scraper/<task_id>/` - Real-time logs

## 🎯 Usage Examples

### Example 1: Find AI Researchers with Moderate Citations

```
Topic: "Artificial Intelligence"
Min Citations: 1000
Max Citations: 10000
Max Profiles: 15
Articles per Profile: 4

Result: Mid-career AI researchers with proven track record
```

### Example 2: Discover Emerging Scholars

```
Topic: "Quantum Computing"
Min Citations: 0
Max Citations: 500
Max Profiles: 25
Articles per Profile: 3

Result: New researchers in quantum computing
```

### Example 3: Contact Top Experts

```
Topic: "Climate Change"
Min Citations: 10000
Max Citations: 100000
Max Profiles: 10
Articles per Profile: 5

Result: Leading climate change researchers
```

## 🔐 Security Features

✅ CSRF Protection
✅ XSS Prevention
✅ SQL Injection Protection
✅ Secure WebSocket Connections
✅ File Upload Validation
✅ Rate Limiting Ready
✅ Admin Authentication

## 📈 Performance

- **Parallel Processing**: 3 threads by default
- **Async WebSocket**: Non-blocking real-time updates
- **Efficient Scraping**: Headless Chrome
- **Smart Caching**: Redis for channel layers
- **Database Optimization**: Indexed queries

## 🔍 Monitoring & Debugging

### Admin Panel

Access: `http://localhost:8000/admin`

Features:
- View all tasks
- Monitor status
- Access logs
- Download files
- Filter and search

### Logging

```python
Logs available at:
├── Django console output
├── WebSocket real-time stream
├── Database (ScrapingLog model)
└── Admin panel interface
```

## 🛠️ Customization Options

### Adjust Thread Count

Edit `scraper/scraper_engine.py`:
```python
max_workers = 3  # Change to desired number
```

### Change Target Years

Edit `scraper/views.py`:
```python
target_years=['2020','2021','2022','2023','2024', '2025']
```

### Modify Citation Limits

Edit frontend form or API call:
```javascript
min_citations: 0,    // Your minimum
max_citations: 20000 // Your maximum
```

## 📚 Documentation Files

| File | Purpose |
|------|---------|
| `README.md` | Complete documentation |
| `QUICK_START.md` | 5-minute setup guide |
| `DEPLOYMENT.md` | Production deployment |
| This file | Project overview |

## 🎓 Learning Resources

If you're new to Django:
1. [Django Documentation](https://docs.djangoproject.com/)
2. [Django Channels](https://channels.readthedocs.io/)
3. [Tailwind CSS](https://tailwindcss.com/docs)

## 🤝 Support & Contribution

### Getting Help

1. Check `README.md` troubleshooting section
2. Review `QUICK_START.md` for common issues
3. Check Django logs in terminal
4. Verify Redis is running
5. Test WebSocket connection in browser console

### Known Limitations

⚠️ Google Scholar may rate-limit
⚠️ Some PDFs may be password-protected
⚠️ OCR accuracy varies with PDF quality
⚠️ CAPTCHA may appear for excessive scraping

## 🎉 What Makes This Special

### Compared to Original Script:

1. **No More Terminal Guessing**
   - Original: Watch terminal scroll by
   - Django: Beautiful web interface with live updates

2. **Precise Filtering**
   - Original: Only max citations
   - Django: Min-Max range for precise targeting

3. **Track Everything**
   - Original: Lost logs after closing terminal
   - Django: Persistent database, admin panel

4. **Professional Output**
   - Original: Auto-save, might lose file
   - Django: Download on-demand, never lose results

5. **Multi-User Ready**
   - Original: One person, one terminal
   - Django: Multiple users, multiple tasks

## 🚀 Next Steps

1. ✅ Start the application
2. ✅ Try a test scrape
3. ✅ Create admin account
4. ✅ Explore the admin panel
5. ✅ Read deployment guide for production

## 📝 License & Usage

This is for educational purposes. Please:
- Respect Google Scholar's Terms of Service
- Don't overload their servers
- Use responsibly and ethically
- Consider rate limiting

## 🎊 Conclusion

You now have a **complete, professional-grade Django application** with:
- ✅ Beautiful web interface
- ✅ Real-time logging
- ✅ Citation range filtering
- ✅ Download functionality
- ✅ Admin panel
- ✅ RESTful API
- ✅ WebSocket support
- ✅ Production-ready deployment guides

**Everything you asked for and more!** 🎉

Enjoy your new Google Scholar Email Scraper! 🚀
