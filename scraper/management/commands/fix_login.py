from django.core.management.base import BaseCommand
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import pickle
import os
import time

class Command(BaseCommand):
    help = 'Open browser for manual Google Scholar login and save cookies'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Opening Chrome for manual login...'))
        
        chrome_options = Options()
        chrome_options.add_argument("--start-maximized")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        try:
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=chrome_options)
            
            driver.get("https://scholar.google.com")
            
            self.stdout.write(self.style.WARNING('\n' + '='*70))
            self.stdout.write(self.style.WARNING('PLEASE LOG IN TO YOUR GOOGLE ACCOUNT IN THE OPENED BROWSER.'))
            self.stdout.write(self.style.WARNING('ONCE LOGGED IN AND ON THE SCHOLAR HOMEPAGE, PRESS ENTER HERE.'))
            self.stdout.write(self.style.WARNING('='*70 + '\n'))
            
            input("Press Enter after logging in...")
            
            cookies = driver.get_cookies()
            cookies_file = 'scholar_cookies.pkl'
            
            with open(cookies_file, 'wb') as f:
                pickle.dump(cookies, f)
                
            self.stdout.write(self.style.SUCCESS(f'Successfully saved {len(cookies)} cookies to {cookies_file}'))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Error: {e}'))
        finally:
            if 'driver' in locals():
                driver.quit()
