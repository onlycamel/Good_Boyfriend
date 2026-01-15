import re
import dns.resolver
import socket
import smtplib
import socks  # Requires PySocks
import random
import os

# Configuration
# Low quality domains that we reject immediately
DISPOSABLE_DOMAINS = {'mailinator.com', 'guerrillamail.com', 'tempmail.com', 'yopmail.com'}
PROXY_FILE = 'proxies.txt'

def load_proxies():
    """Loads SOCKS5 proxies from file."""
    if not os.path.exists(PROXY_FILE):
        return []
    with open(PROXY_FILE, 'r') as f:
        # Filter out empty lines and comments
        return [line.strip() for line in f if line.strip() and not line.startswith('#')]

def get_smtp_connection(host, proxies):
    """
    Connects to an SMTP server. 
    Uses a SOCKS5 proxy if available. Falls back to direct connection if list is empty.
    """
    # 1. DIRECT CONNECTION (No Proxies found)
    if not proxies:
        try:
            # Short timeout (5s) because we don't want to hang if blocked
            return smtplib.SMTP(host, 25, timeout=5), None
        except Exception as e:
            return None, f"Direct Connection Failed: {e}"

    # 2. PROXY CONNECTION
    proxy = random.choice(proxies)
    try:
        # Parse IP:PORT:USER:PASS or IP:PORT
        parts = proxy.split(':')
        ip = parts[0]
        port = int(parts[1])
        user = parts[2] if len(parts) > 2 else None
        pwd = parts[3] if len(parts) > 3 else None

        # Setup the SOCKS5 Tunnel
        s = socks.socksocket()
        s.set_proxy(socks.SOCKS5, ip, port, True, user, pwd)
        s.settimeout(5)
        
        # Connect through the tunnel
        s.connect((host, 25))
        
        # Wrap it in Python's SMTP library
        conn = smtplib.SMTP(timeout=5)
        conn._custom_socket = s
        conn.sock = s
        conn.file = conn.sock.makefile('rb')
        conn.getreply() # Read server greeting
        
        return conn, None
    except Exception as e:
        return None, f"Proxy Error: {e}"

def verify_email_address(email):
    """
    High-Precision Verification (SMTP Handshake).
    Returns: (Status, Score)
    """
    email = str(email).lower().strip()
    proxies = load_proxies()
    score = 100
    
    # 1. SYNTAX CHECK
    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return "Invalid Syntax", 0
    
    user, domain = email.split('@')

    # 2. DISPOSABLE CHECK
    if domain in DISPOSABLE_DOMAINS:
        return "Risky (Disposable Domain)", 10
    
    # 3. DNS CHECK (Find the Mail Server)
    try:
        resolver = dns.resolver.Resolver()
        resolver.timeout = 3.0
        records = resolver.resolve(domain, 'MX')
        # Get the highest priority mail server
        mx_record = str(sorted([(r.preference, r.exchange) for r in records])[0][1])
        # Remove trailing dot if present (e.g. "alt1.gmail.com.")
        mx_record = mx_record.rstrip('.')
    except:
        return "Invalid Domain (No MX)", 0

    # 4. SMTP HANDSHAKE (The Deep Verification)
    try:
        server, err = get_smtp_connection(mx_record, proxies)
        if not server:
            # If connection failed, we fallback to "Unknown" rather than "Invalid"
            # because it might just be a network error.
            return f"Unknown (Connection Refused)", 50

        # Perform the "Hello" routine
        server.helo('gmail.com') # Masquerade as a trusted domain
        server.mail('test@gmail.com')
        code, msg = server.rcpt(email) # The moment of truth
        server.quit()

        if code == 250:
            return "Valid (SMTP Verified)", 100
        elif code == 550:
            return "Invalid (User Not Found)", 10
        elif code == 450 or code == 421:
            return "Unknown (Throttled)", 50
        else:
            return f"Risky (Response: {code})", 40

    except Exception as e:
        return f"Error: {str(e)}", 50