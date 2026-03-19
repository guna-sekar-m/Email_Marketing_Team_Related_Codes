# Quick Start Guide

## 🚀 Get Started in 5 Minutes

### Step 1: Install Redis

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

### Step 2: Run the Startup Script

**Linux/Mac:**
```bash
./start.sh
```

**Windows:**
```cmd
start.bat
```

### Step 3: Access the Application

Open your browser and go to:
```
http://localhost:8000
```

That's it! 🎉

## 📋 What the Startup Script Does

1. ✅ Creates virtual environment (if needed)
2. ✅ Installs all dependencies
3. ✅ Runs database migrations
4. ✅ Starts the server with WebSocket support

## 🎯 How to Use

1. **Enter your research topic** (e.g., "Machine Learning")
2. **Set citation range**:
   - Min: 0 (or higher to filter out less-cited researchers)
   - Max: 20000 (or lower to focus on emerging scholars)
3. **Set max profiles** (how many scholars to process)
4. **Click "Start Scraping"**
5. **Watch live logs** as the scraping happens in real-time
6. **Download results** when complete

## 📊 Example Use Cases

### Finding Emerging Researchers
```
Topic: "Artificial Intelligence"
Min Citations: 100
Max Citations: 1000
Max Profiles: 20
```

### Finding Established Experts
```
Topic: "Climate Change"
Min Citations: 5000
Max Citations: 50000
Max Profiles: 10
```

### Finding New Publications
```
Topic: "Quantum Computing"
Min Citations: 0
Max Citations: 500
Max Profiles: 30
```

## 🔧 Troubleshooting

### Redis Connection Error
```bash
# Check if Redis is running
redis-cli ping

# If not, start it:
sudo service redis-server start  # Linux
brew services start redis         # Mac
```

### Dependencies Not Installing
```bash
# Manually activate venv and install:
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

### Port Already in Use
```bash
# Use a different port:
daphne -b 0.0.0.0 -p 8001 config.asgi:application
# Then access: http://localhost:8001
```

## 📱 Admin Panel

Create an admin user:
```bash
python manage.py createsuperuser
```

Then access:
```
http://localhost:8000/admin
```

## ⚙️ Advanced Configuration

Edit `config/settings.py` to customize:
- Thread count for parallel processing
- Citation limits
- Target years for articles
- Email validation settings

## 🎨 Features Highlights

✅ **Real-time Logs** - See exactly what's happening
✅ **Citation Filtering** - Min/Max range for precise targeting
✅ **Live Statistics** - Track progress in real-time
✅ **Auto Download** - Get Excel file when done
✅ **Professional UI** - Clean, modern interface
✅ **WebSocket Support** - No page refresh needed

## 📞 Need Help?

Check the main [README.md](README.md) for detailed documentation.
