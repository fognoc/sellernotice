"""Turn input bytes (HTML or plain text) into searchable text, the page language and its links."""

import codecs
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from sellernotice import MAX_BYTES


class InputError(Exception):
    """A problem with the input or with fetching it. Shown to the user as one line."""


SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "head"}
BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "td", "th", "dt", "dd", "h1", "h2", "h3", "h4", "h5", "h6",
    "section", "footer", "header", "table", "ul", "ol", "dl", "article", "main", "nav",
    "address", "form", "label", "option", "hr", "aside", "caption", "figcaption", "blockquote",
}
HTML_SUFFIXES = {".html", ".htm", ".xhtml"}
HTML_HINT = re.compile(r"<(!doctype|html|head|body|div|p|a|meta|table|span)\b", re.I)
META_CHARSET = re.compile(rb"""charset\s*=\s*["']?([A-Za-z0-9_.:-]+)""", re.I)


@dataclass
class Page:
    source: str
    kind: str
    text: str
    lang: str = ""
    links: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    final_url: str = ""


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
        self.lang = ""
        self._skip = []
        self._link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html" and attrs.get("lang"):
            self.lang = attrs["lang"].strip()
        if tag == "body" and "head" in self._skip:
            self._skip.clear()  # <head> was never closed
        if tag in SKIP_TAGS:
            self._skip.append(tag)
            return
        if tag in BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "a":
            self._close_link()
            self._link = [attrs.get("href") or "", []]

    def handle_startendtag(self, tag, attrs):
        if tag in SKIP_TAGS:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self._skip:
            if tag == self._skip[-1]:
                self._skip.pop()
            return
        if tag in BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "a":
            self._close_link()

    def handle_data(self, data):
        if self._skip:
            return
        self.parts.append(data)
        if self._link is not None:
            self._link[1].append(data)

    def _close_link(self):
        if self._link is None:
            return
        href, words = self._link
        self._link = None
        text = " ".join("".join(words).split())
        self.links.append((text, href.strip()))
        scheme, _, rest = href.partition(":")
        if scheme.lower() in ("mailto", "tel") and rest:
            # Keep the address of mailto:/tel: links, which often is not in the visible text.
            self.parts.append(" " + rest.split("?")[0] + " ")


def normalize(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[ \t\r\f\v ]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def parse_html(html):
    parser = _Extractor()
    parser.feed(html)
    parser.close()
    parser._close_link()
    links = [(normalize(t), h) for t, h in parser.links]
    return normalize("".join(parser.parts)), parser.lang, links


def decode(data, declared=None):
    """Return (text, note). note is set when some bytes had to be replaced."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    elif b"\x00" in data[:8192]:
        raise InputError("the input looks like a binary file, not HTML or text")
    elif data.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    else:
        encoding = declared or _sniff_charset(data) or "utf-8"
    try:
        codecs.lookup(encoding)
    except LookupError:
        encoding = "utf-8"
    try:
        return data.decode(encoding), None
    except UnicodeDecodeError:
        text = data.decode(encoding, errors="replace")
    if text.count("�") > len(text) * 0.3:
        raise InputError("the input looks like a binary file, not HTML or text")
    return text, f"some bytes were not valid {encoding} and were replaced"


def _sniff_charset(data):
    match = META_CHARSET.search(data[:4096])
    return match.group(1).decode("ascii") if match else None


def looks_like_html(text, name=""):
    return Path(name).suffix.lower() in HTML_SUFFIXES or bool(HTML_HINT.search(text[:5000]))


def build_page(data, source, kind, declared=None, name=""):
    """Make a Page from raw bytes. Raises InputError for empty or binary input."""
    if not data.strip():
        raise InputError("the input is empty")
    raw, note = decode(data, declared)
    if looks_like_html(raw, name):
        text, lang, links = parse_html(raw)
    else:
        text, lang, links = normalize(raw), "", []
    page = Page(source=source, kind=kind, text=text, lang=lang, links=links)
    if note:
        page.notes.append(note)
    return page


def read_file(path_text):
    path = Path(path_text)
    if not path.exists():
        raise InputError(f"no such file: {path_text}")
    if path.is_dir():
        raise InputError(f"this is a folder, not a file: {path_text}")
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError as exc:
        raise InputError(f"could not read the file {path_text}: {exc.strerror or exc}") from exc
    page = build_page(data[:MAX_BYTES], path_text, "file", name=path.name)
    if len(data) > MAX_BYTES:
        page.notes.append("the file is larger than 5 MB; only the first 5 MB were read")
    return page
