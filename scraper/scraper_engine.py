"""
Google Scholar Email Scraper Engine - Django Adapted
Enhanced with live logging support
"""

import time
import re
import random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import pandas as pd
import requests
from io import BytesIO
import PyPDF2
import socket
import dns.resolver
from difflib import SequenceMatcher
import concurrent.futures
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import pickle
import os
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
import urllib.parse
from .vpn_manager import VPNManager

# Lock for thread-safe operations
print_lock = threading.Lock()

# Optional imports
try:
    from PIL import Image
    import pytesseract
    from pdf2image import convert_from_bytes
    OCR_AVAILABLE = True
except:
    OCR_AVAILABLE = False

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except:
    PDFPLUMBER_AVAILABLE = False


class LiveLogger:
    """Logger that sends messages to WebSocket"""
    
    def __init__(self, task_id, channel_layer=None):
        self.task_id = task_id
        self.channel_layer = channel_layer or get_channel_layer()
    
    def log(self, message, log_type='info'):
        """Send log message via WebSocket"""
        if self.channel_layer:
            async_to_sync(self.channel_layer.group_send)(
                f'scraper_{self.task_id}',
                {
                    'type': 'scraper_message',
                    'message': message,
                    'log_type': log_type
                }
            )
        print(message)  # Also print to console

    def update_stats(self, total_profiles=0, emails_extracted=0, progress=0, completed_profiles=0):
        """Send stats update via WebSocket and update database"""
        if self.channel_layer:
            async_to_sync(self.channel_layer.group_send)(
                f'scraper_{self.task_id}',
                {
                    'type': 'scraper_stats',
                    'total_profiles': total_profiles,
                    'emails_extracted': emails_extracted,
                    'progress': progress,
                    'completed_profiles': completed_profiles
                }
            )
        
        # Update database for polling fallback
        try:
            from .models import ScrapingTask
            ScrapingTask.objects.filter(id=self.task_id).update(
                total_profiles_found=total_profiles,
                emails_extracted=emails_extracted,
                progress=progress,
                completed_profiles=completed_profiles
            )
        except Exception as e:
            print(f"Error updating task stats in DB: {e}")


class EmailValidator:
    """Validate email addresses"""
    
    @staticmethod
    def is_valid_format(email):
        pattern = r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}$'
        return re.match(pattern, email) is not None
    
    @staticmethod
    def verify_domain(email):
        try:
            domain = email.split('@')[1]
            dns.resolver.resolve(domain, 'MX')
            return True
        except:
            return False
    
    @classmethod
    def validate_email(cls, email, check_smtp=False):
        result = {
            'email': email,
            'valid_format': False,
            'domain_valid': False,
            'smtp_valid': None,
            'overall_valid': False
        }
        
        result['valid_format'] = cls.is_valid_format(email)
        if not result['valid_format']:
            return result
        
        result['domain_valid'] = cls.verify_domain(email)
        result['overall_valid'] = result['valid_format'] and result['domain_valid']
        
        return result


class AdvancedEmailExtractor:
    """Advanced email extraction"""
    
    @staticmethod
    def extract_from_text(text):
        if not text:
            return []
        
        emails = set()
        
        # Pattern 1: Standard email
        pattern1 = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails.update(re.findall(pattern1, text, re.IGNORECASE))
        
        # Pattern 2: Email with spaces (e.g., "user @ domain.com")
        pattern2 = r'\b([A-Za-z0-9._%+-]+)\s*@\s*([A-Za-z0-9.-]+\.[A-Z|a-z]{2,})\b'
        for match in re.finditer(pattern2, text, re.IGNORECASE):
            emails.add(f"{match.group(1)}@{match.group(2)}")
        
        # Pattern 3: Email with [at] or (at)
        pattern3 = r'\b([A-Za-z0-9._%+-]+)\s*[\[\(]?\s*at\s*[\]\)]?\s*([A-Za-z0-9.-]+\.[A-Z|a-z]{2,})\b'
        for match in re.finditer(pattern3, text, re.IGNORECASE):
            emails.add(f"{match.group(1)}@{match.group(2)}")
        
        # Pattern 4: Email with [dot] or (dot)
        pattern4 = r'\b([A-Za-z0-9._%-]+)\s*@\s*([A-Za-z0-9-]+)\s*[\[\(]?\s*dot\s*[\]\)]?\s*([A-Za-z]{2,})\b'
        for match in re.finditer(pattern4, text, re.IGNORECASE):
            emails.add(f"{match.group(1)}@{match.group(2)}.{match.group(3)}")
            
        # Pattern 5: Contact sections
        contact_patterns = [
            r'(?:email|contact|correspondence)[\s:]+([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',
            r'([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})[\s,;]*(?:corresponding author)',
        ]
        
        for pattern in contact_patterns:
            emails.update(re.findall(pattern, text, re.IGNORECASE))
        
        return list(emails)
    
    @staticmethod
    def extract_from_pdf_pdfplumber(pdf_bytes):
        if not PDFPLUMBER_AVAILABLE:
            return []
        
        try:
            pdf_file = BytesIO(pdf_bytes)
            emails = set()
            
            with pdfplumber.open(pdf_file) as pdf:
                for page in pdf.pages[:3]:
                    text = page.extract_text()
                    if text:
                        found = AdvancedEmailExtractor.extract_from_text(text)
                        emails.update(found)
            
            return list(emails)
        except:
            return []
    
    @staticmethod
    def extract_from_pdf_pypdf2(pdf_bytes):
        try:
            pdf_file = BytesIO(pdf_bytes)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            text = ""
            for page_num in range(min(3, len(pdf_reader.pages))):
                text += pdf_reader.pages[page_num].extract_text()
            
            return AdvancedEmailExtractor.extract_from_text(text)
        except:
            return []
    
    @staticmethod
    def filter_emails(emails):
        """Filter out false positives and system emails"""
        if not emails:
            return []
        
        exclude_domains = [
            'example.com', 'doi.org', 'ieee.org', 'acm.org',
            'springer.com', 'elsevier.com', 'wiley.com', 'arxiv.org',
            'researchgate.net', 'scholar.google.com', 'orcid.org',
            'crossref.org', 'nature.com', 'science.org', 'cell.com',
            'plos.org', 'frontiersin.org', 'mdpi.com', 'copyright',
            'permissions', 'reprint', 'editor', 'review', 'placeholder',
            'n@ure.com' # Common OCR error
        ]
        
        exclude_prefixes = [
            'noreply', 'no-reply', 'donotreply', 'support', 'info', 
            'admin', 'webmaster', 'postmaster', 'sales', 'marketing',
            'copyright', 'permissions', 'editorial', 'editor', 'review'
        ]
        
        valid_emails = []
        for email in emails:
            email_lower = email.lower()
            
            if any(d in email_lower for d in exclude_domains):
                continue
            
            if any(email_lower.startswith(p) for p in exclude_prefixes):
                continue
            
            if email.count('_') > 2 or email.count('.') > 4:
                continue
            
            valid_emails.append(email)
        
        return list(dict.fromkeys(valid_emails))

    @staticmethod
    def calculate_similarity(name, email, threshold=0.5):
        """Calculate similarity between author name and email username"""
        if not name or not email:
            return False, 0.0
        
        try:
            name_lower = name.lower()
            email_user = email.split('@')[0].lower()
            # Normalized versions for ratio calculation (only letters)
            name_norm = re.sub(r'[^a-z]', '', name_lower)
            email_norm = re.sub(r'[^a-z]', '', email_user)
        except:
            return False, 0.0
            
        if not name_norm or not email_norm:
            return False, 0.0
        
        # 1. Direct containment of full normalized strings
        if name_norm in email_norm or email_norm in name_norm:
            return True, 1.0
            
        # 2. Check name parts (e.g. "Karthik" in "nkarthik")
        # Split original name by spaces or dots to get parts
        name_parts = re.split(r'[\s\.\-_]+', name_lower)
        for part in name_parts:
            # Clean part to just letters
            part_clean = re.sub(r'[^a-z]', '', part)
            if len(part_clean) < 3:
                continue
            
            if part_clean in email_norm:
                return True, 0.90
        
        # 3. Fuzzy matching ratio
        ratio = SequenceMatcher(None, name_norm, email_norm).ratio()
        return ratio >= threshold, ratio


class DjangoGoogleScholarScraper:
    """Modified scraper for Django with live logging"""
    
    def __init__(self, task_id, topic, max_profiles=10, min_citations=0, max_citations=20000, 
                 max_articles=4, target_years=None, verify_emails=True, check_smtp=False):
        self.task_id = task_id
        self.logger = LiveLogger(task_id)
        self.topic = topic
        self.max_profiles = max_profiles
        self.min_citations = min_citations
        self.max_citations = max_citations
        self.max_articles = max_articles
        self.target_years = target_years or ['2023', '2024', '2025', '2026']
        self.verify_emails = verify_emails
        self.check_smtp = check_smtp
        self.driver = None
        self.results = []
        self.extractor = AdvancedEmailExtractor()
        self.output_file = f'media/results/scholar_emails_{int(time.time())}.xlsx'
        self.cookies_file = 'scholar_cookies.pkl'
        
        # Ensure output directory exists
        os.makedirs('media/results', exist_ok=True)
        
        # VPN and Control
        self.vpn = VPNManager(self.logger)
        self.stop_event = threading.Event()
        self.consecutive_no_emails = 0
        self.completed_profiles = 0
    
    def setup_driver(self, headless=False):
        """Setup Chrome driver"""
        chrome_options = Options()
        if headless:
            chrome_options.add_argument('--headless=new')
        else:
            chrome_options.add_argument('--start-maximized')
            
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--window-size=1920,1080')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        
        # Add realistic user agents and headers
        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        ]
        chrome_options.add_argument(f'user-agent={random.choice(user_agents)}')
        
        chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        try:
            # Let Selenium 4.x handle driver management natively
            service = Service()
            driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # Load cookies if available
            if os.path.exists(self.cookies_file):
                try:
                    driver.get("https://scholar.google.com")
                    with open(self.cookies_file, "rb") as f:
                        cookies = pickle.load(f)
                        for cookie in cookies:
                            driver.add_cookie(cookie)
                    driver.refresh()
                except Exception as e:
                    self.logger.log(f"Error loading cookies: {e}", 'warning')
            
            return driver
        except Exception as e:
            self.logger.log(f"Error setting up driver: {e}", 'error')
            raise
    
    def auto_login_with_timeout(self, timeout=150):
        """Open a visible browser for manual login with a timeout"""
        # Check if running in Docker
        in_docker = os.path.exists('/.dockerenv') or os.environ.get('DOCKER_CONTAINER', False)
        
        if in_docker:
            self.logger.log("🐳 Running in Docker - skipping manual login window", 'info')
            self.logger.log("ℹ️  Using existing cookies from scholar_cookies.pkl", 'info')
            if not os.path.exists(self.cookies_file):
                self.logger.log("⚠️  No cookies file found! Please run locally first to generate cookies.", 'warning')
            return
        
        self.logger.log("🔐 Starting manual login process...", 'info')
        self.logger.log(f"⏳ You have {timeout} seconds to log in to your Google Account.", 'warning')
        
        # Open visible browser
        login_driver = self.setup_driver(headless=False)
        login_driver.get("https://scholar.google.com")
        
        start_time = time.time()
        login_success = False
        
        try:
            while time.time() - start_time < timeout:
                if self.stop_event.is_set():
                    self.logger.log("🛑 Login process aborted by user.", 'warning')
                    return
                try:
                    current_url = login_driver.current_url
                    page_source = login_driver.page_source.lower()
                    
                    # Check for login success markers
                    if "scholar.google" in current_url and "sign in" not in page_source and "accounts.google.com" not in current_url:
                        login_success = True
                        break
                    
                    # Also check for profile elements
                    if login_driver.find_elements(By.CLASS_NAME, "gs_ai_chpr") or login_driver.find_elements(By.CLASS_NAME, "gsc_1usr"):
                        login_success = True
                        break
                except:
                    pass
                time.sleep(2)
            
            if login_success:
                self.logger.log("✅ Login detected! Saving cookies...", 'success')
                cookies = login_driver.get_cookies()
                with open(self.cookies_file, 'wb') as f:
                    pickle.dump(cookies, f)
            else:
                self.logger.log("⚠️ Login timeout reached. Proceeding with existing session if any.", 'warning')
                
        except Exception as e:
            self.logger.log(f"Error during login: {e}", 'error')
        finally:
            login_driver.quit()
            
    def search_scholars(self):
        """Search for scholars and filter by citations"""
        self.logger.log(f"🔍 Searching for topic: {self.topic}", 'info')
        self.logger.log(f"📊 Citation range: {self.min_citations} - {self.max_citations}", 'info')
        
        self.driver = self.setup_driver(headless=True)
        # Use author search URL for better profile discovery with URL encoding
        encoded_topic = self.topic.replace(' ', '+')
        search_url = f"https://scholar.google.com/citations?hl=en&view_op=search_authors&mauthors={encoded_topic}"
        
        try:
            self.logger.log(f"🌐 Navigating to: {search_url}", 'info')
            self.driver.get(search_url)
            time.sleep(random.uniform(4, 6))
            
            # Check for bot detection and login wall
            page_text = self.driver.page_source.lower()
            if "accounts.google.com" in self.driver.current_url or "sign in" in page_text:
                self.logger.log("⚠️ Google is asking for login. Please run 'python manage.py fix_login' to log in manually.", 'error')
                return []
                
            if "not a robot" in page_text or "gs_captcha" in page_text or "recaptcha" in page_text or "unusual traffic" in page_text:
                self.logger.log("❌ Bot detection (CAPTCHA/Block) encountered. Attempting VPN Rotation...", 'error')
                if self.vpn.rotate_vpn():
                    self.logger.log("🔄 Retrying search with new IP...", 'info')
                    self.driver.get(search_url)
                    time.sleep(random.uniform(5, 8))
                    page_text = self.driver.page_source.lower()
                    if "not a robot" in page_text or "gs_captcha" in page_text or "recaptcha" in page_text or "unusual traffic" in page_text:
                         self.logger.log("❌ Still blocked after VPN rotation. Giving up on search.", 'error')
                         return []
                else:
                    return []
            
            profiles = []
            max_pages = 1000 # Limit pages in search
            current_page = 0
            
            while current_page < max_pages and len(profiles) < self.max_profiles:
                if self.stop_event.is_set():
                    self.logger.log("🛑 Profile search aborted by user.", 'warning')
                    return []
                    
                current_page += 1
                self.logger.log(f"📄 Scanning search page {current_page}...", 'info')
                
                try:
                    profile_cards = self.driver.find_elements(By.CLASS_NAME, "gs_ai_chpr")
                    self.logger.log(f"Found {len(profile_cards)} profiles on this page", 'info')
                    
                    for card in profile_cards:
                        if self.stop_event.is_set():
                            break
                        if len(profiles) >= self.max_profiles:
                            break
                            
                        try:
                            name_link = card.find_element(By.CSS_SELECTOR, "h3.gs_ai_name a")
                            name = name_link.text.strip()
                            profile_url = name_link.get_attribute("href")
                            
                            citations = 0
                            try:
                                cit_element = card.find_element(By.CLASS_NAME, "gs_ai_cby")
                                cit_text = cit_element.text
                                match = re.search(r'(\d[\d,]*)', cit_text)
                                if match:
                                    citations = int(match.group(1).replace(',', ''))
                            except:
                                pass
                            
                            # Filter by citation range
                            if self.min_citations <= citations <= self.max_citations:
                                affiliation = ""
                                try:
                                    aff_element = card.find_element(By.CLASS_NAME, "gs_ai_aff")
                                    affiliation = aff_element.text.strip()
                                except:
                                    pass
                                
                                profiles.append({
                                    'name': name,
                                    'profile_url': profile_url,
                                    'citations': citations,
                                    'affiliation': affiliation
                                })
                                self.logger.log(f"✅ {name} - {citations} citations", 'success')
                            else:
                                self.logger.log(f"⏭️  Skipped {name} - {citations} citations (outside range)", 'warning')
                                
                        except Exception as e:
                            continue
                except Exception as e:
                    self.logger.log(f"Error scanning page: {e}", 'error')
                    break
                
                if len(profiles) >= self.max_profiles:
                    break
                    
                # Try to go to next page (copied logic from reference script)
                try:
                    next_button = None
                    strategies = [
                        (By.CSS_SELECTOR, "button[aria-label='Next']"),
                        (By.CSS_SELECTOR, ".gs_btnPR"),
                        (By.XPATH, "//button[@aria-label='Next']"),
                        (By.XPATH, "//span[@class='gs_ico_nav_next']/parent::*"),
                        (By.XPATH, "//b[text()='Next']/parent::*")
                    ]
                    
                    for by, selector in strategies:
                        try:
                            elements = self.driver.find_elements(by, selector)
                            for el in elements:
                                if el.is_displayed():
                                    if el.get_attribute("disabled") or "gs_btn_dsbl" in el.get_attribute("class"):
                                        next_button = None
                                        break
                                    next_button = el
                                    break
                            if next_button:
                                break
                        except:
                            continue
                    
                    if next_button:
                        next_button.click()
                        time.sleep(random.uniform(3, 5))
                    else:
                        break
                except:
                    break
            
            self.logger.log(f"📋 Total profiles selected: {len(profiles)}", 'success')
            return profiles
            
        except Exception as e:
            self.logger.log(f"Error in search: {e}", 'error')
            return []
    
    def get_recent_articles(self, profile_url, driver=None):
        """Get recent articles from profile with PDF links"""
        if not driver:
            driver = self.driver
            
        try:
            driver.get(profile_url)
            time.sleep(random.uniform(2, 4))
            
            # Wait for articles to load
            try:
                WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, "gsc_a_b")))
            except:
                pass
                
            candidates = []
            rows = driver.find_elements(By.CSS_SELECTOR, "tr.gsc_a_tr")
            
            for i, row in enumerate(rows):
                if self.stop_event.is_set():
                    break
                try:
                    title_elem = row.find_element(By.CSS_SELECTOR, "a.gsc_a_at")
                    title = title_elem.text
                    article_page_url = title_elem.get_attribute('href')
                    
                    year = ""
                    try:
                        year_elem = row.find_element(By.CLASS_NAME, "gsc_a_y")
                        year = year_elem.text.strip()
                    except:
                        pass
                    
                    # Try to find PDF link directly on profile page
                    pdf_url = None
                    try:
                        pdf_container = row.find_element(By.CLASS_NAME, "gs_ggs")
                        pdf_link = pdf_container.find_element(By.TAG_NAME, "a")
                        pdf_url = pdf_link.get_attribute("href")
                    except:
                        pass
                    
                    if not self.target_years or (year in self.target_years):
                        candidates.append({
                            'title': title,
                            'article_page_url': article_page_url,
                            'year': year,
                            'pdf_url': pdf_url,
                            'original_index': i
                        })
                except:
                    continue
            
            # Sort by year (desc) and original index
            if candidates:
                candidates.sort(key=lambda x: (x['year'], -x['original_index']), reverse=True)
            
            return candidates[:self.max_articles]
        except Exception as e:
            if driver:
                self.logger.log(f"Error getting articles for {profile_url}: {e}", 'error')
            return []
    
    def extract_emails_from_article_page(self, article_url, driver):
        """Extract emails from article page"""
        try:
            driver.get(article_url)
            time.sleep(random.uniform(1, 2))
            
            # Try to find PDF link
            pdf_links = driver.find_elements(By.PARTIAL_LINK_TEXT, "PDF")
            pdf_links += driver.find_elements(By.PARTIAL_LINK_TEXT, "pdf")
            pdf_links += driver.find_elements(By.CSS_SELECTOR, "a[href*='.pdf']")
            
            for pdf_link in pdf_links[:3]:
                if self.stop_event.is_set():
                    break
                try:
                    pdf_url = pdf_link.get_attribute('href')
                    response = requests.get(pdf_url, timeout=15, headers={'User-Agent': 'Mozilla/5.0'})
                    
                    if response.status_code == 200 and 'application/pdf' in response.headers.get('Content-Type', ''):
                        emails = self.extractor.extract_from_pdf_pdfplumber(response.content)
                        if not emails:
                            emails = self.extractor.extract_from_pdf_pypdf2(response.content)
                        
                        if emails:
                            filtered = self.extractor.filter_emails(emails)
                            if filtered:
                                return filtered, pdf_url
                except:
                    continue
            
            # Try page text
            page_text = driver.find_element(By.TAG_NAME, "body").text
            emails = self.extractor.extract_from_text(page_text)
            filtered = self.extractor.filter_emails(emails)
            
            return filtered, article_url
            
        except:
            return [], None
    
    def validate_and_display_emails(self, emails):
        """Validate emails"""
        validated = []
        
        for email in emails:
            if self.verify_emails:
                validation = EmailValidator.validate_email(email, self.check_smtp)
                if validation['overall_valid']:
                    validated.append({
                        'email': email,
                        'validation': validation
                    })
            else:
                validated.append({
                    'email': email,
                    'validation': {'overall_valid': True}
                })
        
        return validated
    
    def process_scholar(self, profile):
        """Process a single scholar"""
        if self.stop_event.is_set():
            return None
            
        try:
            self.logger.log(f"🔄 Processing: {profile['name']}", 'info')
            
            driver = self.setup_driver(headless=True)
            
            articles = self.get_recent_articles(profile['profile_url'], driver=driver)
            
            if not articles:
                driver.quit()
                return None
            
            all_emails = []
            email_sources = []
            
            for article in articles:
                if self.stop_event.is_set():
                    break
                emails = []
                source_url = None
                
                # Check direct PDF link first (faster)
                if article.get('pdf_url'):
                    emails, source_url = self.extract_emails_from_article_page(article['pdf_url'], driver)
                    
                # If no emails found or no PDF link, check article page
                if not emails and article.get('article_page_url'):
                    emails, source_url = self.extract_emails_from_article_page(article['article_page_url'], driver)
                
                if emails:
                    validated = self.validate_and_display_emails(emails)
                    
                    if validated:
                        for v in validated:
                            all_emails.append(v['email'])
                            email_sources.append({
                                'email': v['email'],
                                'article': article['title'],
                                'source_url': source_url or 'Unknown',
                                'validation': v['validation']
                            })
                
                time.sleep(random.uniform(0.5, 1.5))
            
            if not all_emails:
                driver.quit()
                return None
            
            unique_emails = list(dict.fromkeys(all_emails))
            
            self.logger.log(f"✅ Found {len(unique_emails)} email(s) for {profile['name']}", 'success')
            
            # Check similarity (logic from reference script)
            similar_emails = []
            for email in unique_emails:
                is_similar, score = self.extractor.calculate_similarity(profile['name'], email)
                if is_similar:
                    similar_emails.append(email)
                self.logger.log(f"   📧 {email} {'🌟' if is_similar else ''}", 'success')
            
            result = {
                'Name': profile['name'],
                'Primary Email': unique_emails[0],
                'All Emails': ', '.join(unique_emails),
                'Similar Emails': ', '.join(similar_emails) if similar_emails else "None",
                'Email Count': len(unique_emails),
                'Citations': profile['citations'],
                'Affiliation': profile['affiliation'],
                'Profile URL': profile['profile_url']
            }
            
            driver.quit()
            return result
            
        except Exception as e:
            self.logger.log(f"❌ Error processing {profile['name']}: {e}", 'error')
            return None
    
    def save_results_to_excel(self):
        """Save results to Excel and return relative path for Django"""
        if self.results:
            try:
                # Ensure the path is correct for saving
                abs_path = self.output_file
                if not abs_path.startswith('media/'):
                    abs_path = os.path.join('media', abs_path)
                
                df = pd.DataFrame(self.results)
                df.to_excel(abs_path, index=False)
                
                self.logger.log(f"📁 Saved {len(self.results)} results to {abs_path}", 'success')
                
                # Return path relative to MEDIA_ROOT for Django's FileField
                relative_path = abs_path.replace('media/', '', 1)
                return relative_path
            except Exception as e:
                self.logger.log(f"❌ Error saving Excel: {e}", 'error')
                return None
        return None
    
    def run(self):
        """Main scraping process"""
        self.logger.log("🚀 Starting Google Scholar Email Scraper", 'info')
        self.logger.log("="*70, 'info')
        
        try:
            # Step 1: Manual Login Window (Integrated)
            self.auto_login_with_timeout(timeout=150)
            
            # Step 2: Search for profiles
            profiles = self.search_scholars()
            
            if self.driver:
                self.driver.quit()
                self.driver = None
            
            if not profiles:
                self.logger.log("❌ No profiles found", 'error')
                return None
            
            self.logger.log(f"🚀 Processing {len(profiles)} profiles with 8 threads...", 'info')
            self.logger.update_stats(total_profiles=len(profiles), progress=0, completed_profiles=0)
            
            emails_found = 0
            self.completed_profiles = 0
            self.consecutive_no_emails = 0
            max_workers = 8
            
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_profile = {executor.submit(self.process_scholar, profile): profile for profile in profiles}
                
                for future in as_completed(future_to_profile):
                    if self.stop_event.is_set():
                        self.logger.log("🛑 Scraping stop requested. Shutting down threads...", 'warning')
                        break
                        
                    profile = future_to_profile[future]
                    try:
                        result = future.result()
                        self.completed_profiles += 1
                        
                        if result:
                            self.results.append(result)
                            if result.get('Email Count'):
                                emails_found += result['Email Count']
                                self.consecutive_no_emails = 0 # Reset on success
                            else:
                                self.consecutive_no_emails += 1
                            
                            self.save_results_to_excel()
                        else:
                            self.consecutive_no_emails += 1
                        
                        # Trigger VPN if 50 consecutive no emails
                        if self.consecutive_no_emails >= 50:
                            self.logger.log("📉 50 consecutive profiles with no emails. Rotating VPN...", 'warning')
                            self.vpn.rotate_vpn()
                            self.consecutive_no_emails = 0 # Reset after rotation
                        
                        # Update real-time stats
                        progress = int((self.completed_profiles / len(profiles)) * 100)
                        self.logger.update_stats(
                            total_profiles=len(profiles),
                            emails_extracted=emails_found,
                            progress=progress,
                            completed_profiles=self.completed_profiles
                        )
                    except Exception as exc:
                        self.logger.log(f"Error processing {profile['name']}: {exc}", 'error')
            
            self.logger.log("="*70, 'info')
            
            if self.stop_event.is_set():
                self.logger.log("🛑 Scraping stopped by user.", 'warning')
            else:
                self.logger.log("✅ ALL TASKS COMPLETED", 'success')
                # Final VPN rotation at the end as requested
                self.logger.log("🔄 Rotating VPN for the next run...", 'info')
                self.vpn.rotate_vpn()
                
            output_file = self.save_results_to_excel()
            
            if output_file:
                self.logger.log(f"Total Profiles Scraped: {len(self.results)}", 'success')
                return output_file
            
            return None
            
        except Exception as e:
            self.logger.log(f"❌ Error occurred: {e}", 'error')
            self.save_results_to_excel()
            return None
        
        finally:
            if self.driver:
                try:
                    self.driver.quit()
                except:
                    pass
