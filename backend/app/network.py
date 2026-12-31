"""Where a reader connects from, for checklists limited to Academia Sinica."""
from ipaddress import IPv4Address, IPv6Address, ip_address

from fastapi import Request

from .config import settings


def _parse(value: str) -> IPv4Address | IPv6Address | None:
    try:
        ip = ip_address(value.strip())
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def client_ip(request: Request) -> IPv4Address | IPv6Address | None:
    """The reader's address behind our own proxies (Caddy, nginx), which each add
    the address they saw to the end of X-Forwarded-For. So read it from the end,
    past the private addresses of our containers: anything further left may be
    made up by the client. The header counts only when a proxy sent the request."""
    peer = _parse(request.client.host) if request.client else None
    if peer is None or peer.is_global:
        return peer
    chain = ",".join(request.headers.getlist("x-forwarded-for"))
    for hop in reversed(chain.split(",") if chain else []):
        ip = _parse(hop)
        if ip is None:
            return None
        if ip.is_global:
            return ip
    return peer


def from_sinica(request: Request) -> bool:
    ip = client_ip(request)
    return ip is not None and any(ip in net for net in settings.sinica_network_list)
