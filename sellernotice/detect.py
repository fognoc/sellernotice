"""Decide, per item, whether its label and value appear in the page text."""

import re
import unicodedata
from dataclasses import dataclass

VALUE_SPAN = 200  # a value counts only on the keyword's line or the next one, and within this many characters
NEAR_SPAN = 80  # a "near" pattern (e.g. a postcode next to a street) must be within this many characters
STATEMENT_SPAN = 200  # a disclosure-on-request statement must start within this many characters after the label
LOW_TEXT = 200  # fewer readable characters than this: the page may be drawn by JavaScript

STATUS_TEXT = {
    "found": "found",
    "label only": "label found, value not recognized",
    "mentioned": "mentioned; the text does not show whether the details are complete",
    "omitted with statement": "a disclosure-on-request statement was found near this item",
    "not found": "not found",
}
STATUS_ORDER = list(STATUS_TEXT)

# us-ca is never guessed: it is not an operator notice and is used only when asked for.
LANG_TO_CODE = {
    "ja": "jp", "de": "de", "de-de": "de", "ko": "kr", "pt-br": "br", "pt": "br",
    "en-gb": "uk", "en-in": "in",
}
WORD_TO_CODE = [("Impressum", "de"), ("CNPJ", "br"), ("GSTIN", "in")]


# Sentence-type items (withdrawal, returns, cancellation): a sentence about the past does not count.
PAST = re.compile(
    r"\bago\b|\bvor\s+\d+|\bhá\s+\d+|\bil y a\s+\d+|\b\d+\s+giorni\s+fa\b|\bhace\s+\d+|\bgeleden\b|\btemu\b"
    "|\\d+\\s*\\u65e5\\u524d|\\d+\\s*\\uc77c\\s*\\uc804",  # Japanese "N days before", Korean "N days ago"
    re.I,
)
# Withdrawing consent, cookies, cash and so on is not withdrawing from a purchase.
NOT_A_PURCHASE = re.compile(
    "\\b(consent|cookies?|permission|application|funds|cash|newsletter)\\b"
    "|einwilligung|consentement|consentimento|\\u540c\\u610f|\\ub3d9\\uc758",  # Japanese / Korean "consent"
    re.I,
)
PERIOD = re.compile("\\d+\\s?(days?|Tagen?|jours|giorni|días|dias|dagen|dni|\\u65e5\\u9593?|\\uc77c)", re.I)
SENTENCE_END = re.compile("[.!?\\u3002\\uff01\\uff1f\\n]")  # also the Japanese full stop and marks
# After a keyword, the end of a sentence followed by more text on the same line: the keyword is part of a running
# sentence ("news by email. Unsubscribe any time"), not a label, so the next line is not its value.
SENTENCE_GOES_ON = re.compile("[.!?]\\s+\\S|[\\u3002\\uff01\\uff1f]\\s*\\S")


@dataclass
class Result:
    item: dict
    status: str
    evidence: str = ""
    confidence: str = ""

    def __post_init__(self):
        # "high" is kept only for a value matched by its shape (status found from a pattern).
        if not self.confidence:
            self.confidence = self.item["confidence"]
        if self.confidence == "high" and self.status != "found":
            self.confidence = "medium"


def keyword_regex(keyword):
    keyword = unicodedata.normalize("NFKC", keyword)
    body = re.escape(keyword)
    if keyword.isascii():
        body = r"(?<![A-Za-z])" + body + r"(?![A-Za-z])"
    return re.compile(body, re.I)


def snippet(text, start, end):
    return " ".join(text[max(0, start - 20):end + 20].split())[:80]


def cnpj_cpf_ok(value):
    digits = [int(c) for c in value if c.isdigit()]
    if len(digits) == 11:
        weights = [list(range(10, 1, -1)), list(range(11, 1, -1))]
    elif len(digits) == 14:
        weights = [[5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]]
    else:
        return False
    if len(set(digits)) == 1:
        return False
    for position, weight in zip((-2, -1), weights, strict=True):
        body = digits[: len(digits) + position]
        remainder = sum(d * w for d, w in zip(body, weight, strict=True)) % 11
        check = 0 if remainder < 2 else 11 - remainder
        if digits[position] != check:
            return False
    return True


VALIDATORS = {"cnpj_cpf": cnpj_cpf_ok}


def value_window(text, hit):
    """From the end of the keyword to the end of the next line, capped at VALUE_SPAN characters.

    Only to the end of the keyword's own line when a sentence ends after the keyword and the line goes on.
    """
    end = text.find("\n", hit.end())
    if end >= 0 and not SENTENCE_GOES_ON.search(text, hit.end(), end):
        end = text.find("\n", end + 1)
    end = len(text) if end < 0 else end
    return hit.end(), min(end, hit.end() + VALUE_SPAN)


def has_near(text, value, near):
    start = max(0, value.start() - NEAR_SPAN)
    for match in re.finditer(near, text[start:value.end() + NEAR_SPAN]):
        first, last = sorted([(value.start(), value.end()), (start + match.start(), start + match.end())])
        if text[first[1]:last[0]].count("\n") <= 1:
            return True
    return False


def preceded_by(text, start, end, detect):
    """True if a word in detect.not_after (e.g. shipping words for a price) is in text[start:end], case ignored.

    Phrases in detect.not_after_ok ("shipping included", "free shipping", ...) are removed first.
    """
    before = text[max(0, start):end].lower()
    for phrase in detect.get("not_after_ok", []):
        before = before.replace(phrase.lower(), " ")
    return any(word.lower() in before for word in detect.get("not_after", []))


def find_combo(text, start, end, detect):
    """First match of detect.pattern in text[start:end] that passes the validator and has detect.near close by.

    A value right after a word in detect.not_after (shipping, postage, ...) is not taken.
    """
    validator = VALIDATORS.get(detect.get("validate", ""))
    near = detect.get("near")
    for value in re.compile(detect["pattern"]).finditer(text, start, end):
        if validator is not None and not validator(value.group(0)):
            continue
        if near and not has_near(text, value, near):
            continue
        if preceded_by(text, max(start, value.start() - 20), value.start(), detect):
            continue
        return value
    return None


def link_hit(links, regexes):
    for link_text, _href in links:
        if any(regex.search(link_text) for regex in regexes):
            return f"link: {link_text}"
    return ""


def find_statement(rule, text, hits):
    """A disclosure-on-request statement right after one of the item's labels."""
    for hit in hits:
        window = text[hit.start():hit.end() + STATEMENT_SPAN]
        for sentence in SENTENCE_END.split(window):
            for spec in rule.get("on_request_statement", []):
                if statement_matches(sentence, spec):
                    return snippet(text, hit.start(), hit.end() + 60)
    return ""


def statement_matches(sentence, spec):
    """All of spec["all"] in one sentence after removing spec["exclude"]; skip-word sentences do not count."""
    if any(word in sentence.lower() for word in spec.get("skip_sentences_with", [])):
        return False
    for word in spec.get("exclude", []):
        sentence = sentence.replace(word, " ")
    return all(re.search(p, sentence, re.I) for p in spec["all"])


def check_value(item, text, hits, rule):
    """detect.value_keywords are labels that count only when the value follows (e.g. 連絡先, "contact")."""
    detect = item["detect"]
    value_only = [m for k in detect.get("value_keywords", []) for m in keyword_regex(k).finditer(text)]
    for hit in sorted(hits + value_only, key=lambda m: m.start()):
        if preceded_by(text, hit.start() - 12, hit.end(), detect):
            continue  # the label itself is part of a shipping line, e.g. "Shipping price"
        value = find_combo(text, *value_window(text, hit), detect)
        if value:
            return Result(item, "found", snippet(text, hit.start(), value.end()))
    if detect.get("standalone"):
        # detect.standalone_near, if set, replaces detect.near for a value with no label (a stricter shape).
        alone = dict(detect, near=detect.get("standalone_near", detect.get("near")))
        value = find_combo(text, 0, len(text), alone)
        if value:
            return Result(item, "found", snippet(text, value.start(), value.end()), "medium")
    statement = find_statement(rule, text, hits) if detect.get("on_request") else ""
    if statement:
        return Result(item, "omitted with statement", statement, "medium")
    if hits:
        return Result(item, "label only", snippet(text, hits[0].start(), hits[0].end()))
    return Result(item, "not found")


def sentence_around(text, hit):
    starts = [m.end() for m in SENTENCE_END.finditer(text, 0, hit.start())]
    start = starts[-1] if starts else 0
    end_match = SENTENCE_END.search(text, hit.end())
    return text[start:end_match.end() if end_match else len(text)]


def check_sentence(item, text, hits):
    """Withdrawal-type items: a phrase in a sentence that is not about the past. Never above medium.

    detect.need, if set, must also be in the same sentence (e.g. "14 days" for the UK cancellation period).
    """
    need = item["detect"].get("need")
    for hit in hits:
        sentence = sentence_around(text, hit)
        if PAST.search(sentence) or NOT_A_PURCHASE.search(sentence):
            continue
        if need and not re.search(need, sentence, re.I):
            continue
        evidence = " ".join(sentence.split())[:100]
        period = PERIOD.search(sentence)
        if period:
            evidence += f" [period: {period.group(0)}]"
        return Result(item, "mentioned", evidence, "medium")
    return Result(item, "not found")


def drop_other_meanings(text, hits, detect):
    """Hits whose sentence matches none of detect.not_in_sentence (e.g. "Datenschutz" for a supervisory authority)."""
    patterns = [re.compile(p, re.I) for p in detect.get("not_in_sentence", [])]
    if not patterns:
        return hits
    return [hit for hit in hits if not any(p.search(sentence_around(text, hit)) for p in patterns)]


def check_item(item, text, links, rule):
    detect = item["detect"]
    regexes = [keyword_regex(k) for k in detect["keywords"]]
    hits = sorted((m for r in regexes for m in r.finditer(text)), key=lambda m: m.start())
    hits = drop_other_meanings(text, hits, detect)
    evidence = link_hit(links, regexes) if detect.get("in_links") else ""
    if evidence:
        return Result(item, "found", evidence, "medium")
    if detect.get("sentence"):
        wording = [m for p in detect.get("sentence_patterns", []) for m in re.finditer(p, text, re.I)]
        wording = drop_other_meanings(text, wording, detect)
        return check_sentence(item, text, sorted(hits + wording, key=lambda m: m.start()))
    if "pattern" in detect:
        return check_value(item, text, hits, rule)
    if hits:
        return Result(item, "mentioned", snippet(text, hits[0].start(), hits[0].end()))
    return Result(item, "not found")


def check_rule(rule, text, links):
    return [check_item(item, text, links, rule) for item in rule["items"]]


def guess_country(page):
    """Return (code, reason) or None."""
    lang = page.lang.lower().replace("_", "-")
    for candidate in (lang, lang.split("-")[0]):
        if candidate in LANG_TO_CODE:
            return LANG_TO_CODE[candidate], f'page language attribute lang="{page.lang}"'
    if re.search("[\\u3040-\\u30ff]", page.text):
        return "jp", "Japanese kana in the text"
    if re.search("[\\uac00-\\ud7a3]", page.text):
        return "kr", "Korean letters in the text"
    for word, code in WORD_TO_CODE:
        if word.lower() in page.text.lower():
            return code, f"the word '{word}' in the text"
    return None


def notice_links(page, rules):
    """Links to other pages whose text looks like a seller notice, privacy or terms page."""
    regexes = [keyword_regex(word) for rule in rules for word in rule.get("link_words", [])]
    found = []
    for text, href in page.links:
        target = href.lower()
        if not href or target.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        if text and any(regex.search(text) for regex in regexes) and (text, href) not in found:
            found.append((text, href))
    return found
