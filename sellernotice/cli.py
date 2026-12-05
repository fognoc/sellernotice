"""Command line entry point: sellernotice check <URL or file> [--country jp,de] / sellernotice countries."""

import argparse
import json
import sys
import traceback

from sellernotice import __version__
from sellernotice.detect import LOW_TEXT, STATUS_ORDER, STATUS_TEXT, check_rule, guess_country, notice_links
from sellernotice.fetch import fetch_linked, fetch_start_page, is_url, same_host_targets
from sellernotice.page import InputError, read_file
from sellernotice.rules import available_codes, load_rule, parse_codes
from sellernotice.wording import fields_for, load_wording

CHECKED_ON = "2026-12-05"
DISCLAIMER = [
    "Important: this checks whether words and patterns appear in the text. It is not advice about the law.",
    f"The item lists come from research dated {CHECKED_ON}; each rule set says how its sources were checked.",
    "Confirm what applies to you with a professional in your country or the responsible authority's own materials.",
]
LEGEND = [
    '"label only" = label found, value not recognized. "mentioned" = a heading or keyword was seen, '
    "but the text does not show whether the details are complete.",
    "CONF = how sure the text match is (high: matched by shape; low: guessed from headings). "
    "SOURCE = how the rule text was checked.",
    "(if it applies) = only some sellers need this item; see --full.",
    "For items marked not found or label only, check that your page states them in plain text.",
]
MAX_LINK_LINES = 3
DE_ONLY_NOTE = ("Germany's rule set here covers the Impressum only. "
                "For withdrawal and pre-contract information, add eu: --country de,eu")
WORDING_HEADING = "Example wording (adapt it; placeholders in [brackets]):"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(f"sellernotice: error: {message} (see sellernotice --help)\n")
        raise SystemExit(2)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--debug", action="store_true", help="show full details when something goes wrong")
    parser = _Parser(prog="sellernotice", parents=[common],
                     description="Check a sales page for the seller notice items each country asks for.")
    parser.add_argument("--version", action="version", version=f"sellernotice {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", parents=[common], help="check a URL, an HTML file or a text file")
    check.add_argument("target", help="http(s) URL, HTML file or text file")
    check.add_argument("--country", help="comma-separated codes, e.g. jp or de,eu (default: guessed from the page)")
    check.add_argument("--json", action="store_true", help="print JSON")
    check.add_argument("--full", action="store_true", help="show basis, source URL and who it applies to")
    check.add_argument("--strict", action="store_true",
                       help="exit with 1 if an item needed by every seller is not found or label only")
    check.add_argument("--follow", action="store_true", help="also read up to 3 linked notice pages on the same host")
    check.add_argument("--wording", metavar="FILE",
                       help="show example wording from FILE (TOML) under items not found or label only")
    countries = sub.add_parser("countries", parents=[common], help="list the supported countries")
    countries.add_argument("--json", action="store_true", help="print JSON")
    return parser


def use_utf8_output():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            # Some wrapped streams (test capture, odd consoles) cannot be reconfigured; keep their encoding.
            continue


def main(argv=None):
    use_utf8_output()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "countries":
            return run_countries(args)
        return run_check(args)
    except InputError as exc:
        return report_error(exc, args.debug, str(exc))
    except Exception as exc:  # any other problem: one line, details only with --debug
        message = f"unexpected problem ({type(exc).__name__}: {exc}); run again with --debug for details"
        return report_error(exc, args.debug, message)


def report_error(exc, debug, message):
    if debug:
        traceback.print_exception(exc)
    print(f"sellernotice: error: {message}", file=sys.stderr)
    return 2


def run_countries(args):
    rules = [load_rule(code) for code in available_codes()]
    if args.json:
        rows = [{k: r[k] for k in ("code", "name", "scope", "status", "checked")} | {"items": len(r["items"])}
                for r in rules]
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    width = max(len(r["status"]) for r in rules)
    print(f"{'CODE':<6} {'ITEMS':<5} {'CHECKED':<10}  {'STATUS':<{width}}  NAME")
    for r in rules:
        print(f"{r['code']:<6} {len(r['items']):<5} {r['checked']:<10}  {r['status']:<{width}}  {r['name']}")
    return 0


def load_target(target):
    return fetch_start_page(target) if is_url(target) else read_file(target)


def choose_rules(country, page):
    if country is not None:
        return [load_rule(code) for code in parse_codes(country)], "given with --country"
    guess = guess_country(page)
    if guess is None:
        known = ", ".join(available_codes())
        raise InputError(f"the country could not be guessed from the page; use --country (one of: {known})")
    code, reason = guess
    return [load_rule(code)], f"guessed from {reason}; use --country to choose"


def follow_links(page, rules):
    if page.kind != "url":
        page.notes.append("--follow works only with an http(s) URL; linked pages were not read")
        return []
    return fetch_linked(page, same_host_targets(page, notice_links(page, rules)))


def strict_hit(report):
    """--strict: an item needed by every seller is not found or has only its label."""
    return any(
        item["status"] in ("not found", "label only") and not item["only_if_it_applies"]
        for country in report["countries"] for item in country["items"]
    )


def run_check(args):
    wording = load_wording(args.wording) if args.wording else None
    page = load_target(args.target)
    rules, chosen_by = choose_rules(args.country, page)
    followed = follow_links(page, rules) if args.follow else []
    report = build_report(page, rules, chosen_by, followed, wording)
    print(render_json(report) if args.json else render_text(report, args.full))
    return 1 if args.strict and strict_hit(report) else 0


def item_record(result):
    item = result.item
    return {
        "id": item["id"], "label": item["label"], "status": result.status,
        "status_text": STATUS_TEXT[result.status], "confidence": result.confidence,
        "source_status": item["source_status"], "only_if_it_applies": bool(item.get("conditional")),
        "basis": item["basis"], "source_url": item["source_url"], "applies": item["applies"],
        "evidence": result.evidence,
    }


def item_records(rule, text, links, wording):
    records = [item_record(r) for r in check_rule(rule, text, links)]
    if wording:
        for record in records:
            record.update(fields_for(wording, rule["code"], record["id"], record["status"]))
    return records


def build_report(page, rules, chosen_by, followed, wording=None):
    text = "\n".join([page.text] + [p.text for p in followed])
    links = page.links + [link for p in followed for link in p.links]
    notes = list(page.notes)
    if len(text) < LOW_TEXT:
        notes.append(f"the page has only {len(text)} characters of readable text, so the results may not "
                     "reflect it (it may be drawn by JavaScript or be an image)")
    codes = [rule["code"] for rule in rules]
    if "de" in codes and "eu" not in codes:
        notes.append(DE_ONLY_NOTE)
    countries = []
    for rule in rules:
        keys = ("code", "name", "scope", "status", "checked")
        record = {k: rule[k] for k in keys} | {"chosen_by": chosen_by, "rule_notes": rule.get("notes", [])}
        record["sources"] = list(dict.fromkeys(item["source_url"] for item in rule["items"]))
        record["items"] = item_records(rule, text, links, wording)
        countries.append(record)
    unread = [] if followed else notice_links(page, rules)
    report = {
        "tool": "sellernotice", "version": __version__,
        "input": {"source": page.source, "kind": page.kind, "final_url": page.final_url,
                  "characters": len(text), "also_read": [p.final_url or p.source for p in followed]},
        "notes": notes, "countries": countries,
        "links_not_read": [{"text": t, "href": h} for t, h in unread],
        "disclaimer": DISCLAIMER,
    }
    if wording:
        report["wording"] = {k: wording[k] for k in ("file", "as_of", "count")}
    return report


def render_json(report):
    return json.dumps(report, ensure_ascii=False, indent=2)


def summary_line(items):
    counts = {status: 0 for status in STATUS_ORDER}
    for item in items:
        counts[item["status"]] += 1
    optional = sum(1 for i in items if i["status"] == "not found" and i["only_if_it_applies"])
    parts = ", ".join(f"{counts[s]} {s}" for s in STATUS_ORDER)
    note = f" ({optional} of them only if they apply)" if optional else ""
    return f"Summary: {parts}{note} (counts of text matches, not a statement about the law)"


def item_lines(item, full):
    suffix = "  (if it applies)" if item["only_if_it_applies"] else ""
    lines = [f"  {item['status']:<23} {item['confidence']:<7} {item['source_status']:<11} {item['label']}{suffix}"]
    if full:
        lines.append(f"      basis: {item['basis']}")
        lines.append(f"      source: {item['source_url']} ({item['source_status']})")
        lines.append(f"      applies: {item['applies']}")
        if item["evidence"]:
            lines.append(f"      seen: {item['evidence']}")
    return lines + wording_lines(item)


def wording_lines(item):
    entries = item.get("example_wording")
    if not entries:
        return []
    lines = [f"      {WORDING_HEADING}"]
    for entry in entries:
        if len(entries) > 1:
            lines.append(f"        Language: {entry['lang']}")
        lines.extend(f"        {line}".rstrip() for line in entry["text"].splitlines())
    sources = dict.fromkeys(e["source"] for e in entries if e["source"])
    lines.extend(f"        Source: {source}" for source in sources)
    if item["wording_note"]:
        lines.append(f"        Note: {item['wording_note']}")
    return lines


def country_lines(country, full):
    lines = [
        f"Country: {country['code']} - {country['name']}, {country['chosen_by']}",
        f"Rules: {country['scope']}",
        f"Rule status: {country['status']}, as of {country['checked']}",
        f"Sources: {' '.join(country['sources'])}",
        "",
        f"  {'STATUS':<23} {'CONF':<7} {'SOURCE':<11} ITEM",
    ]
    for item in country["items"]:
        lines.extend(item_lines(item, full))
    lines.append(summary_line(country["items"]))
    if full:
        lines.extend(f"Rule note: {note}" for note in country["rule_notes"])
    return lines


def input_lines(report):
    info = report["input"]
    lines = [f"Read: {info['source']} ({info['kind']}, {info['characters']} characters of text)"]
    if info["final_url"] and info["final_url"] != info["source"]:
        lines.append(f"Redirected to: {info['final_url']}")
    lines.extend(f"Also read: {url}" for url in info["also_read"])
    lines.extend(f"Note: {note}" for note in report["notes"])
    if "wording" in report:
        info = report["wording"]
        lines.append(f"Wording file: {info['file']} (as of {info['as_of']}; {info['count']} entries; "
                     "sample text to adapt, not advice)")
    return lines


def link_lines(links):
    if not links:
        return []
    lines = ["", "Links that may lead to a notice page (not read; for a URL, --follow reads up to 3 on the same site):"]
    lines.extend(f"  {link['text']} -> {link['href']}" for link in links[:MAX_LINK_LINES])
    if len(links) > MAX_LINK_LINES:
        lines.append(f"  ... and {len(links) - MAX_LINK_LINES} more")
    return lines


def render_text(report, full=False):
    lines = input_lines(report)
    for country in report["countries"]:
        lines.extend(country_lines(country, full))
    lines.extend(LEGEND)
    lines.extend(link_lines(report["links_not_read"]))
    lines.append("")
    lines.extend(report["disclaimer"])
    return "\n".join(lines)
