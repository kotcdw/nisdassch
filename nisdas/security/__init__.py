"""OWASP-aligned security primitives for NISDAS.

Modules:
    validators       — strong password validator (A07)
    lockout          — failed-login tracking and lockout (A07, A09)
    events           — structured security event logger (A09)
    fetch            — SSRF-safe outbound HTTPS fetcher (A10)
    idor             — ownership check helper (A01)
"""
