"""URL input against two local http.server instances in threads. Nothing leaves this machine."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from sellernotice import MAX_BYTES, fetch
from sellernotice.cli import main

ROOT = Path(__file__).resolve().parent.parent
JP_PAGE = (ROOT / "examples/jp-individual.html").read_bytes()
SHOP_LINK = "<html lang='ja'><body><p>shop</p><a href='{href}'>特定商取引法</a></body></html>"
SEEN = {"a": [], "b": []}
PORTS = {}


def make_handler(name):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # name required by http.server
            SEEN[name].append((self.path, self.headers.get("User-Agent")))
            other = f"http://127.0.0.1:{PORTS['b']}"
            routes = {
                "/ok": lambda: self.send_body(JP_PAGE),
                "/tokusho": lambda: self.send_body(JP_PAGE),
                "/shop": lambda: self.send_body(SHOP_LINK.format(href="/tokusho").encode()),
                "/shop-hop": lambda: self.send_body(SHOP_LINK.format(href="/hop").encode()),
                "/shop-other-port": lambda: self.send_body(SHOP_LINK.format(href=f"{other}/tokusho").encode()),
                "/big": lambda: self.send_body(b"<html lang='ja'><body>" + b"a" * (MAX_BYTES + 1000)),
                "/same": lambda: self.redirect("/ok"),
                "/hop": lambda: self.redirect(f"{other}/ok"),
                "/to-b": lambda: self.redirect(f"{other}/ok"),
                "/to-ftp": lambda: self.redirect("ftp://127.0.0.1:2121/x"),
                "/to-localhost": lambda: self.redirect(f"http://localhost:{PORTS['a']}/ok"),
                "/loop": lambda: self.redirect("/loop"),
                "/slow": self.slow,
                "/drip": self.drip,
            }
            routes.get(self.path, lambda: self.send_error(404))()

        def send_body(self, body):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass  # the client stops reading at 5 MB on purpose

        def redirect(self, location):
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def slow(self):
            time.sleep(2)
            self.send_body(JP_PAGE)

        def drip(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            try:
                for _ in range(40):
                    self.wfile.write(b"<p>a</p>" * 100)
                    self.wfile.flush()
                    time.sleep(0.1)
            except ConnectionError:
                pass  # the client gives up on purpose

        def log_message(self, *args):
            pass

    return Handler


def start(name):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(name))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    PORTS[name] = httpd.server_address[1]
    return httpd


@pytest.fixture(scope="module")
def server():
    a, b = start("a"), start("b")
    yield f"http://127.0.0.1:{PORTS['a']}"
    a.shutdown()
    b.shutdown()


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")
    SEEN["a"].clear()
    SEEN["b"].clear()


def run(capsys, *args):
    code = main(list(args))
    out = capsys.readouterr()
    assert "Traceback" not in out.err
    return code, out


def paths(name):
    return [path for path, _ in SEEN[name]]


def test_fetch_ok_with_user_agent(server, capsys):
    code, out = run(capsys, "check", f"{server}/ok", "--json")
    assert code == 0
    status = {i["id"]: i["status"] for i in json.loads(out.out)["countries"][0]["items"]}
    assert status["address"] == "omitted with statement"
    assert SEEN["a"] == [("/ok", "sellernotice/0.2")]


def test_404(server, capsys):
    code, out = run(capsys, "check", f"{server}/missing", "--country", "jp")
    assert code == 2
    assert "HTTP 404" in out.err
    assert len(out.err.strip().splitlines()) == 1


def test_timeout(server, capsys, monkeypatch):
    monkeypatch.setattr(fetch, "TIMEOUT", 0.5)
    code, out = run(capsys, "check", f"{server}/slow", "--country", "jp")
    assert code == 2
    assert "within 0.5 seconds" in out.err


def test_page_time_limit(server, capsys, monkeypatch):
    monkeypatch.setattr(fetch, "PAGE_LIMIT", 1.0)
    started = time.monotonic()
    code, out = run(capsys, "check", f"{server}/drip", "--country", "jp")
    assert code == 2
    assert "longer than 1 seconds" in out.err
    assert time.monotonic() - started < 3


def test_cut_at_5_mb(server, capsys):
    code, out = run(capsys, "check", f"{server}/big", "--country", "jp")
    assert code == 0
    assert "only the first 5 MB were read" in out.out


def test_same_host_redirect_is_followed(server, capsys):
    code, out = run(capsys, "check", f"{server}/same", "--country", "jp")
    assert code == 0
    assert f"Redirected to: {server}/ok" in out.out
    assert "omitted with statement" in out.out


def test_redirect_to_other_port_is_not_followed(server, capsys):
    code, out = run(capsys, "check", f"{server}/to-b", "--country", "jp")
    assert code == 2
    assert paths("b") == []
    assert f"give this address directly: http://127.0.0.1:{PORTS['b']}/ok" in out.err


def test_redirect_to_other_host_name_is_not_followed(server, capsys):
    code, out = run(capsys, "check", f"{server}/to-localhost", "--country", "jp")
    assert code == 2
    assert paths("a") == ["/to-localhost"]
    assert "give this address directly" in out.err


def test_redirect_to_ftp_is_not_followed(server, capsys):
    started = time.monotonic()
    code, out = run(capsys, "check", f"{server}/to-ftp", "--country", "jp")
    assert code == 2
    assert time.monotonic() - started < 5
    assert "ftp://127.0.0.1:2121/x" in out.err


def test_redirect_loop(server, capsys):
    code, out = run(capsys, "check", f"{server}/loop", "--country", "jp")
    assert code == 2
    assert "redirect" in out.err
    assert len(paths("a")) <= 6


def test_connection_refused(capsys):
    code, out = run(capsys, "check", "http://127.0.0.1:9/", "--country", "jp")
    assert code == 2
    assert out.err.startswith("sellernotice: error: ")


def test_links_are_not_fetched_without_follow(server, capsys):
    code, out = run(capsys, "check", f"{server}/shop", "--country", "jp")
    assert code == 0
    assert paths("a") == ["/shop"]
    assert "特定商取引法 -> /tokusho" in out.out


def test_follow_reads_same_host_links(server, capsys):
    code, out = run(capsys, "check", f"{server}/shop", "--country", "jp", "--follow")
    assert code == 0
    assert paths("a") == ["/shop", "/tokusho"]
    assert f"Also read: {server}/tokusho" in out.out
    assert "omitted with statement" in out.out


def test_follow_does_not_go_to_another_port(server, capsys):
    code, _ = run(capsys, "check", f"{server}/shop-other-port", "--country", "jp", "--follow")
    assert code == 0
    assert paths("b") == []


def test_follow_link_that_redirects_elsewhere(server, capsys):
    code, out = run(capsys, "check", f"{server}/shop-hop", "--country", "jp", "--follow")
    assert code == 0
    assert paths("b") == []
    assert f"A redirect to another site was not followed: 127.0.0.1:{PORTS['b']}" in out.out


@pytest.mark.parametrize(
    ("start_url", "target", "allowed"),
    [
        ("http://a.example/x", "http://a.example/y", True),
        ("http://a.example/x", "https://a.example/y", True),
        ("http://a.example:8080/x", "https://a.example/y", False),
        ("https://a.example/x", "http://a.example/y", False),
        ("http://a.example/x", "http://www.a.example/y", False),
        ("http://a.example/x", "ftp://a.example/y", False),
        ("http://a.example/x", "file:///etc/passwd", False),
    ],
)
def test_redirect_rule(start_url, target, allowed):
    assert fetch.redirect_allowed(start_url, target) is allowed


@pytest.mark.parametrize(
    ("start_url", "target", "allowed"),
    [
        ("http://a.com/", "http://www.a.com/", True),
        ("http://a.com/", "https://www.a.com/", True),
        ("https://www.a.com/", "https://a.com/", True),
        ("https://a.com/", "http://www.a.com/", False),
        ("http://a.com:8080/", "http://www.a.com:8080/", False),
        ("http://a.com/", "http://a.com.evil.com/", False),
        ("http://a.com/", "http://evil-a.com/", False),
        ("http://a.com/", "http://www.a.com.evil.com/", False),
        ("http://a.com/", "http://www.www.a.com/", False),
        ("http://a.com/", "http://user:pw@a.com/", False),
    ],
)
def test_www_rule_for_the_start_page(start_url, target, allowed):
    assert fetch.redirect_allowed(start_url, target, allow_www=True) is allowed


def test_www_rule_is_off_for_linked_pages():
    assert fetch.redirect_allowed("http://a.com/", "http://www.a.com/") is False


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://user:secret@127.0.0.1:9/", "addresses with a user name or password are not read"),
        ("http://[::1", "not a valid address"),
        ("http://127.0.0.1:99999/", "not a valid address"),
    ],
    ids=["userinfo", "broken-ipv6", "bad-port"],
)
def test_bad_addresses(capsys, url, message):
    code, out = run(capsys, "check", url, "--country", "jp")
    assert code == 2
    assert out.err.strip() == f"sellernotice: error: {message}"


def test_errors_do_not_show_query_strings(server, capsys):
    code, out = run(capsys, "check", f"{server}/missing?token=secret", "--country", "jp")
    assert code == 2
    assert "secret" not in out.err
    assert f"{server}/missing" in out.err


def test_opener_has_no_ftp_file_or_data_handler():
    names = {type(h).__name__ for h in fetch.build_opener_for("http://a.example/").handlers}
    assert not names & {"FTPHandler", "CacheFTPHandler", "FileHandler", "DataHandler"}
    assert "HTTPHandler" in names
