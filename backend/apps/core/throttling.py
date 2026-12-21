"""Rate limits that count a home network once.

DRF counts anonymous requests per client address. An IPv6 customer owns a whole /64 (2^64 addresses)
and can send every request from a new one, so an IPv6 visitor is counted by that /64 instead. IPv4 is
counted by address, as before. Signed-in members are always counted by account.
"""

from __future__ import annotations

import ipaddress
from typing import Any

from rest_framework.throttling import (
    AnonRateThrottle,
    BaseThrottle,
    ScopedRateThrottle,
    SimpleRateThrottle,
    UserRateThrottle,
)


def network_of(address: str | None) -> str:
    """The unit a visitor is counted by: an IPv4 address, or the /64 an IPv6 address sits in."""
    text = (address or "").strip()
    try:
        ip = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return text
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


def visitor_network(request: Any) -> str:
    return network_of(BaseThrottle().get_ident(request))


class _ByNetwork(SimpleRateThrottle):
    def get_ident(self, request: Any) -> str:
        return network_of(super().get_ident(request))


class AnonThrottle(_ByNetwork, AnonRateThrottle):
    pass


class UserThrottle(_ByNetwork, UserRateThrottle):
    pass


class ScopedThrottle(_ByNetwork, ScopedRateThrottle):
    pass
