"""Bind each direct connection to a reviewed, freshly resolved numeric peer."""
import asyncio
from contextlib import nullcontext
from ipaddress import ip_address, ip_network
import socket
import ssl

from .policy import Blocked


# Use the same conservative exclusions on Python 3.11 and newer releases.
_GLOBAL_V6 = ip_network("2000::/3")
_SPECIAL = tuple(map(ip_network, (
    "192.0.0.0/24", "192.88.99.0/24", "2001::/23", "2002::/16", "3fff::/20",
)))


def public(value):
    if not isinstance(value, str) or "%" in value:
        raise Blocked("address")
    try:
        ip = ip_address(value)
    except ValueError:
        raise Blocked("address") from None
    if (not ip.is_global or ip.is_multicast or ip.is_reserved
            or (ip.version == 6 and ip not in _GLOBAL_V6)
            or any(ip in net for net in _SPECIAL)):
        raise Blocked("address")
    return ip


async def resolve(host, port):
    answers = await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    return [addr[0] for _, _, _, _, addr in answers]


async def dial(target, grant, resolver, connect, guard=nullcontext):
    """Never hand a DNS name to the connector as a routing destination."""
    try:
        answers = await resolver(target.host, target.port)
    except TimeoutError:
        raise
    except OSError:
        raise Blocked("dns") from None
    if not answers:
        raise Blocked("dns")
    peers = [public(value) for value in answers]
    if any(str(ip) not in grant["addresses"] for ip in peers):
        raise Blocked("egress")
    peer = peers[0]
    options = {}
    if target.port == 443:
        # PROTOCOL_TLS_CLIENT enforces hostname and certificate validation.
        # Avoid inheriting a key log path from the process environment.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs()
        options.update(ssl=context, server_hostname=target.host)
    # Resolution may have outlived a staged reservation.
    with guard(target):
        opening = connect(str(peer), target.port,
                          family=socket.AF_INET if peer.version == 4 else socket.AF_INET6,
                          flags=socket.AI_NUMERICHOST, limit=8192, **options)
    reader, writer = await opening
    try:
        remote = writer.get_extra_info("peername")
        if not remote or public(remote[0]) != peer or remote[1] != target.port:
            raise Blocked("peer")
        if options and not writer.get_extra_info("ssl_object"):
            raise Blocked("tls")
        return reader, writer, str(peer)
    except BaseException:
        writer.close()
        raise
