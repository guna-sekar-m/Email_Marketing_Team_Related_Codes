import subprocess
import time
import random
import logging
import os

logger = logging.getLogger(__name__)

class VPNManager:
    """Manager for PIA VPN using piactl"""
    
    REGIONS = [
        "macao",
        "indonesia",
        "singapore",
        "nepal",
        "vietnam",
        "philippines",
        "us-new-york",
        "us-california",
        "uk-london",
        "ca-toronto",
        "de-frankfurt"
    ]

    def __init__(self, live_logger=None):
        self.live_logger = live_logger
        self.piactl_path = self._find_piactl()
        self.credentials_file = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'credential.txt'))
        self.temp_login_file = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'temp_pia_login.txt'))
        self.last_ip = None

    def _find_piactl(self):
        """Find the piactl executable path"""
        # 1. Try PATH
        try:
            result = subprocess.run("where piactl", shell=True, capture_output=True, text=True)
            if result.returncode == 0:
                return "piactl"
        except:
            pass
            
        # 2. Try default install location on Windows
        win_path = r"C:\Program Files\Private Internet Access\piactl.exe"
        if os.path.exists(win_path):
            return f'"{win_path}"'
            
        return "piactl" # Fallback

    def _log(self, message, log_type='info'):
        if self.live_logger:
            self.live_logger.log(message, log_type)
        else:
            # Strip emojis for console if needed, but here we'll just print
            print(f"[{log_type.upper()}] {message}")

    def run_cmd(self, cmd):
        # Substitute command with absolute path if needed
        if cmd.startswith("piactl"):
            cmd = cmd.replace("piactl", self.piactl_path, 1)
            
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
            return result
        except subprocess.TimeoutExpired:
            self._log("VPN command timed out", 'error')
            return None
        except Exception as e:
            self._log(f"VPN command error: {e}", 'error')
            return None

    def _get_current_ip(self):
        """Get current public IP"""
        res = self.run_cmd("piactl get pubip")
        if res and res.stdout:
            return res.stdout.strip()
        return None

    def _ensure_logged_in(self):
        """Ensure we are logged in to PIA"""
        try:
            # Check connection state - if we can't get it, we might need login
            state = self.run_cmd("piactl get connectionstate")
            if not state or state.returncode != 0 or "Error" in state.stderr:
                self._log("VPN: Attempting to log in...", 'info')
                # ... (rest of login logic remains same)
                if not os.path.exists(self.credentials_file):
                    self._log(f"VPN: Credential file not found at {self.credentials_file}", 'error')
                    return False
                
                # Parse credentials
                username = None
                password = None
                with open(self.credentials_file, 'r') as f:
                    for line in f:
                        if line.startswith('VPN_ID='):
                            username = line.split('=')[1].strip()
                        elif line.startswith('VPN_PASS='):
                            password = line.split('=')[1].strip()
                
                if not username or not password:
                    self._log("VPN: Missing username or password in credential.txt", 'error')
                    return False
                
                # Create temporary login file for piactl (format: user\npass)
                with open(self.temp_login_file, 'w') as f:
                    f.write(f"{username}\n{password}\n")
                
                try:
                    login_cmd = f'piactl login "{self.temp_login_file}"'
                    result = self.run_cmd(login_cmd)
                    if result and result.returncode == 0:
                        self._log("✅ VPN: Successfully logged in", 'success')
                        return True
                    else:
                        error = result.stderr if result else "Unknown error"
                        self._log(f"❌ VPN: Login failed: {error}", 'error')
                        return False
                finally:
                    # Clean up temp file
                    if os.path.exists(self.temp_login_file):
                        os.remove(self.temp_login_file)
            return True
        except Exception as e:
            self._log(f"VPN: Login check error: {e}", 'error')
            return False

    def rotate_vpn(self):
        """Rotate VPN to a random region"""
        # Ensure logged in first
        if not self._ensure_logged_in():
            return False
            
        # Get current IP before rotation
        if not self.last_ip:
            self.last_ip = self._get_current_ip()
            
        region = random.choice(self.REGIONS)
        self._log(f"🌐 VPN: Switching to {region}...", 'warning')
        
        # 1. Disconnect and wait until fully disconnected
        self.run_cmd("piactl disconnect")
        
        # Wait for Disconnected state
        disconnected = False
        for _ in range(10):  # 10s max
            state_result = self.run_cmd("piactl get connectionstate")
            if state_result and "Disconnected" in state_result.stdout:
                disconnected = True
                break
            time.sleep(1)
            
        if not disconnected:
            self._log("VPN: Failed to reach Disconnected state", 'error')
            # Proceed anyway, might work
            
        # 2. Set region
        self.run_cmd(f"piactl set region {region}")
        time.sleep(1)
        
        # 3. Connect
        self.run_cmd("piactl connect")
        
        # Wait for connection (max 30s)
        start_time = time.time()
        connected = False
        while time.time() - start_time < 30:
            state_result = self.run_cmd("piactl get connectionstate")
            if state_result and "Connected" in state_result.stdout:
                connected = True
                # Extra wait for routing to stabilize
                time.sleep(2)
                break
            time.sleep(2)
        
        if connected:
            new_ip = self._get_current_ip()
            if new_ip == self.last_ip and new_ip is not None:
                self._log(f"⚠️ VPN: Connected to {region} but IP did not change! ({new_ip})", 'warning')
            else:
                self._log(f"✅ VPN: Connected to {region}. New IP: {new_ip}", 'success')
                self.last_ip = new_ip
            return True
        else:
            self._log(f"❌ VPN: Failed to connect to {region}", 'error')
            return False

    def disconnect(self):
        """Disconnect VPN"""
        self._log("🌐 VPN: Disconnecting...", 'info')
        self.run_cmd("piactl disconnect")
