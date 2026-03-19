# Google Scholar Email Scraper - Django Application

A professional Django-based web application for scraping and extracting verified email addresses from Google Scholar profiles with real-time logging and progress tracking.

## Features

✨ **Key Features:**
- 🎯 **Citation Range Filtering** - Filter scholars by minimum and maximum citations
- 📊 **Real-time Log Streaming** - View live scraping progress via WebSocket
- 💾 **Automatic Excel Export** - Download results in Excel format
- 🎨 **Professional UI** - Modern, responsive design with Tailwind CSS
- ⚡ **Parallel Processing** - Multi-threaded scraping for faster results
- ✅ **Email Validation** - Verify email format and domain MX records
- 📧 **Advanced Email Extraction** - OCR support for scanned PDFs
- 🔄 **Live Progress Tracking** - Real-time statistics and status updates

## Installation

### Prerequisites

1. **Python 3.8+**
2. **Google Chrome Browser**
3. **Redis Server** (for WebSocket support)

### Step 1: Clone or Extract the Project

```bash
cd scholar_scraper_django
```

### Step 2: Create Virtual Environment

```bash
python -m venv venv

# Activate virtual environment
# On Linux/Mac:
source venv/bin/activate

# On Windows:
venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Install System Dependencies

**For OCR Support (Optional but recommended):**

**Ubuntu/Debian:**
```bash
sudo apt-get update
sudo apt-get install tesseract-ocr poppler-utils
```

**macOS:**
```bash
brew install tesseract poppler
```

**Windows:**
- Download Tesseract: https://github.com/UB-Mannheim/tesseract/wiki
- Download Poppler: https://github.com/oschwartz10612/poppler-windows/releases/

### Step 5: Install and Start Redis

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

**Windows:**
- Download Redis: https://github.com/microsoftarchive/redis/releases
- Or use WSL (Windows Subsystem for Linux)

### Step 6: Database Setup

```bash
python manage.py makemigrations
python manage.py migrate
```

### Step 7: Create Admin User (Optional)

```bash
python manage.py createsuperuser
```

## Running the Application

### Option 1: Development Server (Recommended for Testing)

```bash
# Start Django with Channels support
python manage.py runserver
```

Or use Daphne (ASGI server):

```bash
daphne -b 0.0.0.0 -p 8000 config.asgi:application
```

### Option 2: Production Server

For production, use Daphne with supervisor or systemd:

```bash
daphne -b 0.0.0.0 -p 8000 config.asgi:application
```

## Usage

1. **Open your browser** and navigate to:
   ```
   http://localhost:8000
   ```

2. **Fill in the search parameters:**
   - **Research Topic**: Enter your research topic (e.g., "Machine Learning", "Climate Change")
   - **Minimum Citations**: Set the minimum citation count (default: 0)
   - **Maximum Citations**: Set the maximum citation count (default: 20000)
   - **Max Profiles**: Number of profiles to process (1-50)
   - **Articles per Profile**: Number of articles to scan per profile (1-10)

3. **Click "Start Scraping"**
   - The system will start processing in the background
   - Live logs will appear in real-time showing progress
   - Statistics will update automatically

4. **Download Results**
   - When scraping completes, a download button will appear
   - Click to download the Excel file with all extracted emails

## Admin Panel

Access the Django admin panel at:
```
http://localhost:8000/admin
```

Use your superuser credentials to:
- View all scraping tasks
- Monitor task status
- Access logs
- Download result files

## Architecture

```
scholar_scraper_django/
├── config/                 # Django project configuration
│   ├── settings.py        # Main settings
│   ├── urls.py           # URL routing
│   ├── asgi.py           # ASGI config for WebSocket
│   └── wsgi.py           # WSGI config
├── scraper/              # Main application
│   ├── models.py         # Database models
│   ├── views.py          # HTTP views
│   ├── urls.py           # App URL routing
│   ├── consumers.py      # WebSocket consumers
│   ├── routing.py        # WebSocket routing
│   ├── scraper_engine.py # Core scraping logic
│   ├── admin.py          # Admin configuration
│   └── templates/        # HTML templates
├── media/                # Generated files
│   └── results/          # Excel output files
├── manage.py             # Django management script
└── requirements.txt      # Python dependencies
```

## API Endpoints

### Web Interface
- `GET /` - Main scraper interface

### API Endpoints
- `POST /start/` - Start a new scraping task
- `GET /task/<id>/status/` - Get task status
- `GET /task/<id>/download/` - Download result file
- `GET /task/<id>/logs/` - Get task logs

### WebSocket
- `ws://localhost:8000/ws/scraper/<task_id>/` - Real-time log streaming

## Features Explained

### Citation Range Filtering
Unlike the original script that only had a maximum citation limit, this Django app allows you to:
- Set **minimum citations** to filter out low-impact researchers
- Set **maximum citations** to focus on emerging scholars
- Create precise citation ranges (e.g., 100-5000 for mid-career researchers)

### Real-time Logging
- **WebSocket-based** live log streaming
- Color-coded log levels (info, success, warning, error)
- Auto-scrolling terminal view
- No page refresh needed

### Download System
- Results automatically saved as Excel (.xlsx)
- Download button appears when scraping completes
- Files stored in `media/results/` directory
- Accessible via admin panel

## Troubleshooting

### WebSocket Not Working
```bash
# Make sure Redis is running
redis-cli ping
# Should return: PONG

# Restart Redis if needed
sudo service redis-server restart
```

### Chrome Driver Issues
```bash
# The app uses webdriver-manager which auto-downloads ChromeDriver
# If issues occur, manually install:
pip install --upgrade webdriver-manager
```

### Permission Errors
```bash
# Make sure media directory is writable
chmod -R 755 media/
```

### OCR Not Working
```bash
# Verify Tesseract installation
tesseract --version

# Install if missing
sudo apt-get install tesseract-ocr
```

## Performance Tips

1. **Adjust Thread Count**: Modify `max_workers` in `scraper_engine.py` (default: 3)
2. **Reduce Articles**: Lower the "Articles per Profile" for faster processing
3. **Citation Range**: Narrow the citation range to reduce search time
4. **Disable SMTP**: Set `check_smtp=False` for faster email validation

## Security Notes

⚠️ **Important for Production:**

1. Change `SECRET_KEY` in `config/settings.py`
2. Set `DEBUG = False` in production
3. Configure `ALLOWED_HOSTS` properly
4. Use HTTPS for WebSocket connections (WSS://)
5. Set up proper authentication
6. Use environment variables for sensitive data

## Known Limitations

- Google Scholar may rate-limit requests
- CAPTCHA may appear for excessive scraping
- Some PDFs may not be accessible
- OCR accuracy depends on PDF quality

## License

This project is for educational purposes only. Please respect Google Scholar's Terms of Service and use responsibly.

## Support

For issues or questions:
1. Check the troubleshooting section
2. Review Django logs: `python manage.py runserver` output
3. Check browser console for WebSocket errors
4. Verify all dependencies are installed

## Credits

- Built with Django 5.0
- WebSocket support via Django Channels
- UI designed with Tailwind CSS
- Scraping powered by Selenium
- PDF parsing with PyPDF2 and pdfplumber
