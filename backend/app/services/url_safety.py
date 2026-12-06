import ipaddress
import socket
from urllib.parse import urlparse


_NAT64_NET = ipaddress.IPv6Network("64:ff9b::/96")


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj in _NAT64_NET:
        # Unwrap RFC 6052 NAT64 address to inspect the underlying IPv4 target
        ip_obj = ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def extract_hostname(url: str) -> str:
    """Return normalized lowercase hostname without www. prefix or port."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host


def is_safe_public_url(url: str) -> tuple[bool, str]:
    """
    Validate that URL uses http/https and does not resolve to loopback,
    private, link-local, or reserved IP ranges (SSRF protection).
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False, "Only http and https URLs are supported."

    hostname = parsed.hostname
    if not hostname:
        return False, "Missing hostname in URL."

    if hostname in ("localhost", "127.0.0.1", "::1") or hostname.endswith(".local"):
        return False, "Localhost and internal hostnames are blocked."

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        # Allow DNS failure to be handled cleanly by domain reachability checks
        return True, ""

    for entry in addr_info:
        ip_str = entry[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
            if _is_blocked_ip(ip_obj):
                return False, f"Resolved IP {ip_str} is not a public address."
        except ValueError:
            continue

    return True, ""
