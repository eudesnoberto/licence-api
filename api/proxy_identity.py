"""Identidade do cliente encaminhada entre as duas APIs do mesmo operador."""
import hashlib
import hmac
from ipaddress import ip_address
import time


def proxy_headers(secret, client_ip):
    ip = str(ip_address(client_ip))
    stamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), f"{ip}|{stamp}".encode(), hashlib.sha256).hexdigest()
    return {"X-EPR-Proxy-IP": ip, "X-EPR-Proxy-Time": stamp, "X-EPR-Proxy-Signature": signature}


def verified_client_ip(headers, secret):
    if not secret:
        return None
    ip = headers.get("X-EPR-Proxy-IP", "")
    stamp = headers.get("X-EPR-Proxy-Time", "")
    signature = headers.get("X-EPR-Proxy-Signature", "")
    try:
        if abs(time.time() - int(stamp)) > 60:
            return None
        ip = str(ip_address(ip))
    except ValueError:
        return None
    expected = hmac.new(secret.encode(), f"{ip}|{stamp}".encode(), hashlib.sha256).hexdigest()
    return ip if hmac.compare_digest(signature, expected) else None
