import os
import sys
import time

# Add current directory to path
sys.path.append(os.getcwd())

from scraper.vpn_manager import VPNManager

def run_pia_get(v, item):
    res = v.run_cmd(f"piactl get {item}")
    return res.stdout.strip() if res and res.stdout else "N/A"

def test_multi_rotation():
    v = VPNManager()
    print("🚀 Starting multi-rotation test with diagnostics...")
    
    for i in range(3):
        print(f"\n--- Rotation {i+1} ---")
        print(f"Pre-state: {run_pia_get(v, 'connectionstate')} at {run_pia_get(v, 'region')}")
        
        success = v.rotate_vpn()
        
        print(f"Rotation {i+1} result: {success}")
        print(f"Post-state: {run_pia_get(v, 'connectionstate')}")
        print(f"Post-region: {run_pia_get(v, 'region')}")
        print(f"VPN IP: {run_pia_get(v, 'vpnip')}")
        print(f"Pub IP: {run_pia_get(v, 'pubip')}")
        time.sleep(5)

if __name__ == "__main__":
    test_multi_rotation()
