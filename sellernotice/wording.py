"""Read a wording file (--wording FILE): example text per country item, shown under items not found or label only.

Format (TOML): as_of = "YYYY-MM-DD", then [[wording]] tables with country, item, lang, text and optional
note (one line) and source (the item's source_url in the rule file).
"""

import re
import tomllib
from pathlib import Path

from sellernotice.page import InputError
from sellernotice.rules import available_codes, load_rule

SHOWN_FOR = ("not found", "label only")
REQUIRED = ("country", "item", "lang", "text")
ENTRY_KEYS = set(REQUIRED) | {"note", "source"}
DATE_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}")
LANG_SHAPE = re.compile(r"[a-z]{2}")
ENTRY_HEADER = re.compile(r"^\s*\[\[\s*wording\s*\]\]")


def load_wording(path):
    """Return {"file", "as_of", "count", "entries": {(country, item): [entry, ...]}}. Raises InputError."""
    raw = _read(path)
    try:
        data = tomllib.loads(raw)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"wording file {path}: not valid TOML: {exc}") from exc
    _check_top(path, data)
    header_lines = [n for n, line in enumerate(raw.splitlines(), 1) if ENTRY_HEADER.match(line)]
    entries, seen, rules = {}, set(), {}
    for number, entry in enumerate(data["wording"], 1):
        line = f" (line {header_lines[number - 1]})" if number <= len(header_lines) else ""
        where = f"wording file {path}: [[wording]] entry {number}{line}"
        _check_fields(where, entry)
        _check_target(where, entry, rules)
        key = (entry["country"], entry["item"], entry["lang"])
        if key in seen:
            raise InputError(f"{where}: a second entry for country '{key[0]}', item '{key[1]}', lang '{key[2]}'")
        seen.add(key)
        entries.setdefault(key[:2], []).append(entry)
    return {"file": str(path), "as_of": data["as_of"], "count": len(seen), "entries": entries}


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"wording file {path} could not be read: {exc}") from exc


def _check_top(path, data):
    where = f"wording file {path}"
    unknown = sorted(set(data) - {"as_of", "wording"})
    if unknown:
        raise InputError(f"{where}: unknown top-level key '{unknown[0]}' (keys: as_of, wording)")
    if "as_of" not in data:
        raise InputError(f'{where}: missing \'as_of\' (for example: as_of = "2026-12-05")')
    if not isinstance(data["as_of"], str) or not DATE_SHAPE.fullmatch(data["as_of"]):
        raise InputError(f'{where}: \'as_of\' must be a quoted string like "2026-12-05"')
    if not isinstance(data.get("wording"), list) or not data["wording"]:
        raise InputError(f"{where}: no [[wording]] entries")


def _check_fields(where, entry):
    if not isinstance(entry, dict):
        raise InputError(f"{where}: must be a table")
    unknown = sorted(set(entry) - ENTRY_KEYS)
    if unknown:
        raise InputError(f"{where}: unknown field '{unknown[0]}' (fields: {', '.join(sorted(ENTRY_KEYS))})")
    for key in REQUIRED:
        if key not in entry:
            raise InputError(f"{where}: missing field '{key}'")
    for key, value in entry.items():
        if not isinstance(value, str):
            raise InputError(f"{where}: field '{key}' must be a string, not {type(value).__name__}")
        if not value.strip():
            raise InputError(f"{where}: field '{key}' is empty")
    if not LANG_SHAPE.fullmatch(entry["lang"]):
        raise InputError(f"{where}: field 'lang' must be a two-letter code such as ja, de, en, pt")
    if "\n" in entry.get("note", ""):
        raise InputError(f"{where}: field 'note' must be one line")


def _check_target(where, entry, rules):
    code = entry["country"]
    if code not in available_codes():
        raise InputError(f"{where}: field 'country': unknown code '{code}' (known: {', '.join(available_codes())})")
    if code not in rules:
        rules[code] = {item["id"]: item for item in load_rule(code)["items"]}
    item = rules[code].get(entry["item"])
    if item is None:
        raise InputError(f"{where}: field 'item': '{entry['item']}' is not an item of {code} "
                         f"(items: {', '.join(rules[code])})")
    if "source" in entry and entry["source"] != item["source_url"]:
        raise InputError(f"{where}: field 'source' must be the item's source_url in the rule file: "
                         f"{item['source_url']}")


def fields_for(wording, code, item_id, status):
    """The example_wording and wording_note fields for one item of the report."""
    entries = wording["entries"].get((code, item_id), []) if status in SHOWN_FOR else []
    notes = list(dict.fromkeys(entry["note"] for entry in entries if "note" in entry))
    return {
        "example_wording": [{"lang": e["lang"], "text": e["text"].strip("\n"), "source": e.get("source")}
                            for e in entries],
        "wording_note": " ".join(notes) or None,
    }
