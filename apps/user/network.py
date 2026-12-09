"""Client-IP helpers shared by middleware and session services."""

from __future__ import annotations

import ipaddress

from django.conf import settings
from django.http import HttpRequest


def _is_trusted_proxy(ip: str) -> bool:
    """Return whether ``ip`` matches any configured entry in ``DJANKI_TRUSTED_PROXIES``."""
    trusted = getattr(settings, "DJANKI_TRUSTED_PROXIES", ())
    if not trusted:
        return False
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for entry in trusted:
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if address.version == network.version and address in network:
            return True
    return False


def client_ip(request: HttpRequest) -> str | None:
    """Return the client IP, honoring ``X-Forwarded-For`` only from trusted proxies."""
    remote_addr = request.META.get("REMOTE_ADDR")
    if not remote_addr:
        return None
    if _is_trusted_proxy(remote_addr):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        hops = [part.strip() for part in forwarded.split(",") if part.strip()]
        for hop in reversed(hops):
            try:
                ipaddress.ip_address(hop)
            except ValueError:
                continue
            if not _is_trusted_proxy(hop):
                return hop
    return remote_addr
