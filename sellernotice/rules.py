"""Load the per-country rule files in sellernotice/rules/<code>.toml."""

import re
import tomllib
from importlib import resources

from sellernotice.page import InputError

CODE_SHAPE = re.compile(r"[a-z]{2}(-[a-z]{2})?")
ORDER = ["jp", "de", "eu", "uk", "br", "kr", "in", "us-ca"]
RULE_KEYS = ["code", "name", "scope", "status", "checked", "items"]
ITEM_KEYS = ["id", "label", "basis", "source_url", "source_status", "applies", "detect", "confidence"]
SOURCE_STATUSES = {"primary", "reprint", "secondary", "unconfirmed"}
CONFIDENCES = {"high", "medium", "low"}
RULE_STATUSES = {
    "checked against the primary text",
    "primary source opened; wording confirmed from a summary, not word for word",
    "draft: from reprints or secondary sources",
}


def available_codes():
    folder = resources.files("sellernotice") / "rules"
    found = {entry.name[:-5] for entry in folder.iterdir()
             if entry.name.endswith(".toml") and not entry.name.startswith("_")}
    return [code for code in ORDER if code in found] + sorted(found - set(ORDER))


def load_phrases():
    """Per-language wording lists shared by all countries (rules/_phrases.toml)."""
    path = resources.files("sellernotice") / "rules" / "_phrases.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def load_rule(code):
    path = resources.files("sellernotice") / "rules" / f"{code}.toml"
    if not CODE_SHAPE.fullmatch(code) or not path.is_file():
        known = ", ".join(available_codes())
        raise InputError(f"unknown country code '{code}'. Known codes: {known}")
    rule = tomllib.loads(path.read_text(encoding="utf-8"))
    phrases = load_phrases()
    for item in rule["items"]:
        detect = item["detect"]
        languages = detect.get("phrase_languages", [])
        detect["sentence_patterns"] = detect.get("sentence_patterns", []) + [
            p for lang in languages for p in phrases[lang]
        ]
    return rule


def parse_codes(text):
    codes = [part.strip().lower() for part in text.split(",") if part.strip()]
    if not codes:
        raise InputError("no country given; use --country with a code, for example: --country jp")
    return list(dict.fromkeys(codes))
