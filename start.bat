@echo off
echo ========================================
echo Google Scholar Email Scraper - Startup
echo ========================================
echo.

REM Check if virtual environment exists
if not exist "venv\" (
    echo Virtual environment not found!
    echo Creating virtual environment...
    python -m venv venv
    echo Virtual environment created
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Check if dependencies are installed
python -c "import django" 2>nul
if errorlevel 1 (
    echo Installing dependencies...
    pip install -r requirements.txt
    echo Dependencies installed
)

REM Run migrations
echo Running database migrations...
python manage.py makemigrations --noinput
python manage.py migrate --noinput
echo Database migrated

echo.
echo ========================================
echo Starting Django Server with Daphne
echo ========================================
echo.
echo Access the application at: http://localhost:8000
echo Admin panel at: http://localhost:8000/admin
echo.
echo Press Ctrl+C to stop the server
echo.

REM Start server
daphne -b 0.0.0.0 -p 8000 config.asgi:application   
