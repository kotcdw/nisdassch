"""OWASP A10 — SSRF-safe outbound HTTPS fetcher.

Refuses to connect to private, loopback, link-local, and multicast ranges,
and only allows explicit HTTPS. Pass this to any code that fetches a URL
supplied by a user (webhooks, image proxies, OAuth callbacks).
"""
import ipaddress
import socket
import urllib.parse

import requests


class SSRFError(Exception):
    pass


ALLOWED_SCHEMES = {'https'}
BLOCKED_NETWORKS = [
    ipaddress.ip_network(cidr) for cidr in [
        '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16',
        '127.0.0.0/8', '169.254.0.0/16', '::1/128', 'fc00::/7', 'fe80::/10',
        '0.0.0.0/8', '100.64.0.0/10', '198.18.0.0/15', '192.0.0.0/24',
        '192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24', '224.0.0.0/4',
    ]
]


def _resolved_ok(host: str) -> bool:
    try:
        for family, _t, _p, _c, sa in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(sa[0])
            if any(ip in net for net in BLOCKED_NETWORKS):
                return False
    except socket.gaierror:
        return False
    return True


def safe_get(url: str, *, timeout: int = 10, allow_redirects: bool = False, **kwargs):
    """Fetch a URL with SSRF guards. Redirects are OFF by default; enable only when safe."""
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ALLOWED_SCHEMES:
        raise SSRFError(f'Scheme {parts.scheme!r} is not allowed; only HTTPS.')
    if not parts.hostname:
        raise SSRFError('URL has no host.')
    if not _resolved_ok(parts.hostname):
        raise SSRFError(f'Host {parts.hostname!r} resolves to a blocked network.')
    return requests.get(url, timeout=timeout, allow_redirects=allow_redirects, **kwargs)
