#!/bin/bash

echo "========================================"
echo "Google Scholar Email Scraper - Startup"
echo "========================================"
echo ""

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found!"
    echo "Creating virtual environment..."
    python3 -m venv venv
    echo "✅ Virtual environment created"
fi

# Activate virtual environment
echo "🔄 Activating virtual environment..."
source venv/bin/activate

# Check if dependencies are installed
if ! python -c "import django" 2>/dev/null; then
    echo "📦 Installing dependencies..."
    pip install -r requirements.txt
    echo "✅ Dependencies installed"
fi

# Check if Redis is running
echo "🔍 Checking Redis..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "⚠️  Redis is not running!"
    echo "Please start Redis with: sudo service redis-server start"
    echo "Or on Mac: brew services start redis"
    exit 1
fi
echo "✅ Redis is running"

# Run migrations
echo "🔄 Running database migrations..."
python manage.py makemigrations --noinput
python manage.py migrate --noinput
echo "✅ Database migrated"

# Collect static files (optional)
# echo "📦 Collecting static files..."
# python manage.py collectstatic --noinput

echo ""
echo "========================================"
echo "🚀 Starting Django Server with Daphne"
echo "========================================"
echo ""
echo "Access the application at: http://localhost:8000"
echo "Admin panel at: http://localhost:8000/admin"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Start server
daphne -b 0.0.0.0 -p 8000 config.asgi:application
