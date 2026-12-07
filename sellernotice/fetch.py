"""Fetch one URL with urllib. Only the URL given (and, with --follow, a few same-site links) is contacted.

Redirects are followed only to the same host name and port (or from http to https on the same host),
at most 5 times. The opener is built by hand with no ftp, file or data handlers.
Only public addresses are contacted: a connection (redirects included) is made only when no address the host
name resolves to is loopback, private, link-local or otherwise not public, and only to the addresses checked.
"""

import http.client
import ipaddress
import re
import socket
import ssl
import time
import urllib.request
from urllib.error import HTTPError, URLError
from urllib.parse import urldefrag, urljoin, urlsplit

from sellernotice import MAX_BYTES, USER_AGENT
from sellernotice.page import InputError, build_page

TIMEOUT = 15.0  # seconds per network operation
PAGE_LIMIT = 30.0  # seconds per page in total
FOLLOW_LIMIT = 90.0  # seconds for the whole run with --follow
MAX_FOLLOW = 3
MAX_REDIRECTS = 5
CHUNK = 64 * 1024
SCHEME_MESSAGE = "only http and https addresses or local files are read"
SCHEME_SHAPE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
DEFAULT_PORTS = {"http": 80, "https": 443}
SSL_HINT = "hint: save the page from your browser and pass the file instead"
NAT64 = ipaddress.ip_network("64:ff9b::/96")
NOT_PUBLIC_V6 = tuple(ipaddress.ip_network(n) for n in ("::/96", "::ffff:0:0/96", "::ffff:0:0:0/96", "fec0::/10"))


class RedirectRefused(Exception):
    def __init__(self, url):
        super().__init__(url)
        self.url = url


def is_url(text):
    """True for anything with a scheme (http:, ftp:, javascript:, data:, ...), except Windows drive letters."""
    match = SCHEME_SHAPE.match(text)
    return bool(match) and len(match.group(1)) > 1


def check_scheme(url):
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        _ = parts.port  # raises ValueError for a port that is not a number in range
    except ValueError as exc:
        raise InputError("not a valid address") from exc
    if scheme not in DEFAULT_PORTS:
        raise InputError(SCHEME_MESSAGE)
    if not parts.hostname:
        raise InputError("not a valid address")
    if parts.username is not None or parts.password is not None:
        raise InputError("addresses with a user name or password are not read")
    return parts


def clean_url(url):
    """The URL without user name, password, query string or fragment, for messages."""
    try:
        parts = urlsplit(url)
        port = f":{parts.port}" if parts.port else ""
        host = parts.hostname or ""
    except ValueError:
        return "(not a valid address)"
    host = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{host}{port}{parts.path}"


def site_of(url):
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        return scheme, (parts.hostname or "").lower(), parts.port or DEFAULT_PORTS.get(scheme), parts
    except ValueError:
        return "", "", None, None


def _same_or_www(host, new_host):
    return host and new_host and (new_host == "www." + host or host == "www." + new_host)


def redirect_allowed(start_url, target_url, allow_www=False):
    """Same host name and port, or http to https on the same host with default ports.

    With allow_www (the page given on the command line only), also www.<host> <-> <host> on default ports.
    """
    scheme, host, port, _ = site_of(start_url)
    new_scheme, new_host, new_port, parts = site_of(target_url)
    if new_scheme not in DEFAULT_PORTS or parts is None or parts.username or parts.password:
        return False
    default_ports = port == DEFAULT_PORTS.get(scheme) and new_port == DEFAULT_PORTS[new_scheme]
    if new_host != host:
        if not (allow_www and _same_or_www(host, new_host) and default_ports):
            return False
        return new_scheme == scheme or (scheme, new_scheme) == ("http", "https")
    if new_scheme == scheme:
        return new_port == port
    return (scheme, new_scheme) == ("http", "https") and default_ports


class _SameSiteRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS
    max_repeats = 1

    def __init__(self, start_url, allow_www):
        super().__init__()
        self.start_url = start_url
        self.allow_www = allow_www

    def redirect_request(self, req, *rest):
        # rest is (fp, code, msg, headers, newurl), as urllib calls it
        target = urljoin(req.full_url, rest[-1])
        if not redirect_allowed(self.start_url, target, self.allow_www):
            raise RedirectRefused(target)
        return super().redirect_request(req, *rest[:-1], target)


def is_public_address(ip):
    """False for loopback, private, link-local, shared, reserved, multicast and unspecified addresses.

    IPv6 forms that carry an IPv4 address are refused (IPv4-compatible, -mapped, -translated), and so is the old
    site-local range; for NAT64 (64:ff9b::/96) the IPv4 address inside is judged.
    """
    address = ipaddress.ip_address(ip.split("%")[0])
    if address.version == 6:
        if address in NAT64:
            address = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        elif any(address in network for network in NOT_PUBLIC_V6):
            return False
    return address.is_global and not address.is_multicast


def public_addresses(host, port):
    """getaddrinfo results for host. InputError if any address it resolves to is not public."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for *_, sockaddr in infos:
        if not is_public_address(sockaddr[0]):
            raise InputError(f"{host} resolves to a private or local address ({sockaddr[0]}); it is not read")
    return infos


def connect_public(address, timeout, source_address=None):
    """socket.create_connection, but only to the checked addresses, so a second lookup cannot change them."""
    host, port = address
    error = OSError(f"no address found for {host}")
    for *_, sockaddr in public_addresses(host, port):
        try:
            return socket.create_connection(sockaddr[:2], timeout, source_address)
        except OSError as exc:
            error = exc
    raise error


class _PublicHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = connect_public  # http.client opens its socket through this attribute


class _PublicHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = connect_public  # as above; TLS is set up on the socket it returns


PUBLIC_CONNECTIONS = {
    http.client.HTTPConnection: _PublicHTTPConnection,
    http.client.HTTPSConnection: _PublicHTTPSConnection,
}


class _PublicOnly:
    """Direct: connect only to public addresses. Through a proxy (which may be on this machine): check the
    target's name first, then connect to the proxy as usual."""

    def do_open(self, http_class, req, **kwargs):
        target = urlsplit(req.full_url)
        if req.host != target.netloc:  # urllib has set a proxy for this request
            public_addresses(target.hostname, target.port or DEFAULT_PORTS[target.scheme])
            return super().do_open(http_class, req, **kwargs)
        return super().do_open(PUBLIC_CONNECTIONS[http_class], req, **kwargs)


class _PublicHTTPHandler(_PublicOnly, urllib.request.HTTPHandler):
    pass


class _PublicHTTPSHandler(_PublicOnly, urllib.request.HTTPSHandler):
    pass


def build_opener_for(start_url, allow_www=False):
    opener = urllib.request.OpenerDirector()
    handlers = [
        urllib.request.ProxyHandler(),
        urllib.request.UnknownHandler(),
        _PublicHTTPHandler(),
        _PublicHTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        _SameSiteRedirect(start_url, allow_www),
        urllib.request.HTTPErrorProcessor(),
    ]
    for handler in handlers:
        opener.add_handler(handler)
    return opener


def _read_limited(response, host, deadline):
    chunks, size = [], 0
    read = getattr(response, "read1", response.read)  # read1 returns what has arrived, so the deadline is checked
    while size <= MAX_BYTES:
        if time.monotonic() > deadline:
            raise InputError(f"{host} took longer than {PAGE_LIMIT:g} seconds to send the page")
        chunk = read(min(CHUNK, MAX_BYTES + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks)


def host_of(url):
    """host[:port] for messages, without user name or password."""
    _, host, _, parts = site_of(url)
    if parts is None:
        return "(not a valid address)"
    host = f"[{host}]" if ":" in host else host
    return f"{host}:{parts.port}" if parts.port else host


def _download(url, host, deadline, allow_www):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    timeout = max(0.1, min(TIMEOUT, deadline - time.monotonic()))
    with build_opener_for(url, allow_www).open(request, timeout=timeout) as response:
        data = _read_limited(response, host, deadline)
        return data, response.headers.get_content_charset(), response.geturl()


def fetch_page(url, deadline=None, allow_www=False):
    """GET the URL and return a Page. Raises InputError, or RedirectRefused for a redirect to another site."""
    check_scheme(url)
    host = host_of(url)
    deadline = min(deadline or float("inf"), time.monotonic() + PAGE_LIMIT)
    try:
        data, charset, final_url = _download(url, host, deadline, allow_www)
    except HTTPError as exc:
        if 300 <= exc.code < 400:
            raise InputError(f"too many redirects or a redirect loop at {clean_url(url)}") from exc
        raise InputError(f"the server answered HTTP {exc.code} for {clean_url(url)}") from exc
    except URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise InputError(f"no answer from {host} within {TIMEOUT:g} seconds") from exc
        hint = f"\n{SSL_HINT}" if isinstance(exc.reason, ssl.SSLCertVerificationError) else ""
        raise InputError(f"could not connect to {host}: {exc.reason}{hint}") from exc
    except TimeoutError as exc:
        raise InputError(f"no answer from {host} within {TIMEOUT:g} seconds") from exc
    except (http.client.HTTPException, OSError, ValueError) as exc:
        raise InputError(f"could not read the answer from {host}: {exc}") from exc
    page = build_page(data[:MAX_BYTES], url, "url", declared=charset, name=urlsplit(final_url).path)
    page.final_url = final_url
    if len(data) > MAX_BYTES:
        page.notes.append("the page is larger than 5 MB; only the first 5 MB were read")
    return page


def fetch_start_page(url):
    """The page given on the command line. A redirect to another site stops the run (exit 2)."""
    try:
        return fetch_page(url, allow_www=True)
    except RedirectRefused as exc:
        target = clean_url(exc.url)
        raise InputError(f"this address redirects elsewhere; give this address directly: {target}") from exc


def same_host_targets(page, links):
    """Absolute URLs on the same host name and port for the given (text, href) links, at most MAX_FOLLOW."""
    base = page.final_url or page.source
    _, host, port, _ = site_of(base)
    here = urldefrag(base)[0]
    targets = []
    for _text, href in links:
        target = urldefrag(urljoin(base, href))[0]
        scheme, target_host, target_port, parts = site_of(target)
        if parts is None or parts.username or parts.password:
            continue
        if scheme not in DEFAULT_PORTS or (target_host, target_port) != (host, port):
            continue
        if target != here and target not in targets:
            targets.append(target)
    return targets[:MAX_FOLLOW]


def fetch_linked(page, targets):
    """Fetch --follow targets within FOLLOW_LIMIT. Problems become notes on the page, not errors."""
    deadline = time.monotonic() + FOLLOW_LIMIT
    followed = []
    for url in targets:
        if time.monotonic() > deadline:
            page.notes.append(f"stopped reading linked pages after {FOLLOW_LIMIT:g} seconds")
            break
        try:
            followed.append(fetch_page(url, deadline))
        except RedirectRefused as exc:
            page.notes.append(f"A redirect to another site was not followed: {host_of(exc.url)}")
        except InputError as exc:
            page.notes.append(f"linked page not read: {exc}")
    return followed
