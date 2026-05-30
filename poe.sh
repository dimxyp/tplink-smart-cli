#!/usr/bin/env python3
import argparse
import requests

# ==== CONFIG ====
SWITCH_IP = "192.168.1.102"  # Βάλε την IP του switch σου
USERNAME = "admin"
PASSWORD = "YOUR_PASSWORD"    # Βάλε τον κωδικό σου

BASE_URL = f"http://{SWITCH_IP}/"
LOGIN_URL = BASE_URL + "logon.cgi"
POE_SET_CGI_URL = BASE_URL + "data/poe_config.cgi" 

def login_and_get_session() -> requests.Session:
    s = requests.Session()
    
    try:
        s.get(BASE_URL, timeout=5)
    except Exception as e:
        print(f"Login: FAILED (Initial GET error: {e})")
        return None

    payload = {
        "username": USERNAME,
        "password": PASSWORD,
        "logon": "Login",
    }
    
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": BASE_URL + "Logout.htm"
    }

    try:
        r = s.post(LOGIN_URL, data=payload, headers=headers, timeout=5)
        if "wrong" in r.text.lower() or "invalid" in r.text.lower():
            print("Login: FAILED (Wrong Username or Password)")
            return None
        print("Login: OK")
        return s
    except Exception as e:
        print(f"Login: FAILED (POST error: {e})")
        return None

def set_poe_state(session: requests.Session, port: int, enabled: bool) -> None:
    pstate = 1 if enabled else 2  # 1 = ON, 2 = OFF
    
    payload = {
        "name_pstate": pstate,
        "name_ppriority": 3,
        "name_ppowerlimit": 5,
        "name_ppowerlimit2": "(30w)",
        f"sel_{port}": 1,
        "applay": "Apply"
    }

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": BASE_URL + "main/poe_config.htm"
    }

    try:
        r = session.post(POE_SET_CGI_URL, data=payload, headers=headers, timeout=5)
        
        if r.status_code == 404:
            print(f"Port {port}: FAILED (404 Not Found - Το μοντέλο αυτό δεν έχει το poe_config.cgi)")
        elif r.status_code == 200:
            status = "ON" if enabled else "OFF"
            print(f"Port {port}: PoE turned {status}!")
        else:
            print(f"Port {port}: FAILED (HTTP {r.status_code})")
    except Exception as e:
        print(f"Error: {e}")

def main():
    parser = argparse.ArgumentParser(description="TP-Link PoE Control Only")
    parser.add_argument("-p", "--port", type=int, required=True, help="Port number")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--on", action="store_true", help="PoE ON")
    group.add_argument("--off", action="store_true", help="PoE OFF")
    
    args = parser.parse_args()
    
    session = login_and_get_session()
    if session:
        set_poe_state(session, args.port, enabled=args.on)

if __name__ == "__main__":
    main()
