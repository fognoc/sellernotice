"""Broken or unusual inputs: no Traceback, and the exit code we promise (0 ran, 2 input problem)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def run_cli(*args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "sellernotice", *args],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", env=env, timeout=120,
    )
    assert "Traceback" not in done.stderr
    assert "Traceback" not in done.stdout
    return done


def write(tmp_path, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


BROKEN = {
    "empty.html": (lambda: b"", 2),
    "blank.txt": (lambda: b"   \n\n  ", 2),
    "image.png": (lambda: b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)) * 20, 2),
    "one-line.txt": (lambda: ("電話 03-0000-0000 " + "あ" * 1_500_000).encode("utf-8"), 0),
    "over-5mb.html": (lambda: b"<html lang='ja'><body>" + b"a" * (6 * 1024 * 1024), 0),
    "bad-bytes.html": (lambda: b"<html lang='ja'><body>\x80\x81 \xe3\x81 price 100\xff</body></html>", 0),
    "unclosed.html": (lambda: "<html lang='ja'><body><div><p>電話番号 03-0000-0000<a href='x'>特商法".encode(), 0),
    "unclosed-script.html": (lambda: b"<html lang='ja'><body><p>hello</p><script>var a = '<p>", 0),
    "unclosed-head.html": (lambda: "<html lang='ja'><head><title>x</title><body>電話番号 03-0000-0000".encode(), 0),
}


@pytest.mark.parametrize("name", list(BROKEN), ids=list(BROKEN))
def test_broken_files(tmp_path, name):
    make, code = BROKEN[name]
    done = run_cli("check", write(tmp_path, name, make()), "--country", "jp")
    assert done.returncode == code, done.stderr
    if code == 2:
        assert len(done.stderr.strip().splitlines()) == 1
        assert done.stderr.startswith("sellernotice: error: ")


def test_replaced_bytes_are_noted(tmp_path):
    path = write(tmp_path, "bad.html", b"<html><body>\x80\x81 abc\xff</body></html>")
    done = run_cli("check", path, "--country", "jp")
    assert "were replaced" in done.stdout


def test_unclosed_head_still_reads_body(tmp_path):
    path = write(tmp_path, "h.html", "<html><head><title>x</title><body>電話番号 03-0000-0000".encode())
    done = run_cli("check", path, "--country", "jp")
    assert "found                   high    primary     Phone number" in done.stdout


def test_low_text_page_is_noted(tmp_path):
    path = write(tmp_path, "spa.html", b"<html><body><div id='app'></div><script>render()</script></body></html>")
    done = run_cli("check", path, "--country", "jp")
    assert done.returncode == 0
    assert "characters of readable text, so the results may not reflect it" in done.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["check", "no-such-file.html", "--country", "jp"],
        ["check", "examples", "--country", "jp"],
        ["check", "file:///C:/Windows/win.ini", "--country", "jp"],
        ["check", "ftp://example.com/page.html", "--country", "jp"],
        ["check", "examples/jp-complete.html", "--country", "zz"],
        ["check", "examples/jp-complete.html", "--country", ","],
        ["check"],
        ["nonsense"],
    ],
)
def test_input_errors_exit_2_with_one_line(args):
    done = run_cli(*args)
    assert done.returncode == 2
    assert len(done.stderr.strip().splitlines()) == 1


@pytest.mark.parametrize(
    "target",
    ["javascript:alert(1)", "data:text/html,<p>hi</p>", "file:///C:/Windows/win.ini", "ftp://example.com/a"],
    ids=["javascript", "data", "file", "ftp"],
)
def test_other_schemes_get_one_clear_message(target):
    done = run_cli("check", target, "--country", "jp")
    assert done.returncode == 2
    assert done.stderr.strip() == "sellernotice: error: only http and https addresses or local files are read"


def test_empty_country_option():
    done = run_cli("check", "examples/jp-complete.html", "--country", "")
    assert done.returncode == 2
    assert "no country given" in done.stderr


def test_output_is_utf8_even_with_another_locale_encoding():
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    done = subprocess.run(
        [sys.executable, "-m", "sellernotice", "check", "examples/jp-individual.html", "--country", "jp"],
        cwd=ROOT, capture_output=True, env=env, timeout=60,
    )
    assert done.returncode == 0
    out = done.stdout.decode("utf-8")
    assert "\u30d7\u30e9\u30a4\u30d0\u30b7\u30fc" in out
    assert "\\x" not in out and "\\u" not in out


def test_country_that_cannot_be_guessed(tmp_path):
    path = write(tmp_path, "plain.txt", b"Hello. We sell things. Price 10.")
    done = run_cli("check", path)
    assert done.returncode == 2
    assert "--country" in done.stderr


def test_debug_shows_details(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "sellernotice", "check", "no-such-file.html", "--debug"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert done.returncode == 2
    assert "Traceback" in done.stderr
