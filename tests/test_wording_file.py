"""--wording FILE: example text shown under items not found or label only, and the checks on the file."""

import json
import ssl
import tomllib
from pathlib import Path
from urllib.error import URLError

import pytest
from test_wording import EXAMPLES, banned_words

from sellernotice import fetch
from sellernotice.cli import main
from sellernotice.rules import load_rule

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "examples/wording-sample.toml"
PACK = ROOT / "pack/wording-full.toml"
DE_PAGE = str(ROOT / EXAMPLES[2])
HEADING = "      Example wording (adapt it; placeholders in [brackets]):"
PACK_COUNTRIES = {"jp": ["ja"], "de": ["de"], "eu": ["en", "de"], "uk": ["en"], "br": ["pt"]}


def run(capsys, *args):
    code = main(["check", *args])
    out = capsys.readouterr()
    return code, out.out, out.err


def write(tmp_path, text):
    path = tmp_path / "w.toml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_option_is_listed_in_help(capsys):
    with pytest.raises(SystemExit):
        main(["check", "--help"])
    assert "--wording FILE" in capsys.readouterr().out


def test_option_needs_a_file_name(capsys):
    with pytest.raises(SystemExit) as done:
        main(["check", DE_PAGE, "--wording"])
    assert done.value.code == 2
    assert "--wording" in capsys.readouterr().err


def test_sample_has_13_entries_jp_de_eu_uk_br():
    data = tomllib.loads(SAMPLE.read_text(encoding="utf-8"))
    assert data["as_of"] == "2026-12-05"
    assert sorted(entry["country"] for entry in data["wording"]) == (
        ["br"] * 2 + ["de"] * 2 + ["eu"] * 4 + ["jp"] * 3 + ["uk"] * 2
    )


def test_text_output_shows_wording_under_missing_item(capsys):
    code, out, _ = run(capsys, DE_PAGE, "--country", "de", "--wording", str(SAMPLE))
    assert code == 0
    lines = out.splitlines()
    email = next(i for i, line in enumerate(lines) if line.endswith("Email address (fast electronic contact)"))
    assert lines[email].lstrip().startswith("not found")
    assert lines[email + 1] == HEADING
    assert lines[email + 2] == "        E-Mail: [E-Mail-Adresse]"
    assert any(line.startswith("        Note: ") for line in lines[email + 2:email + 6])
    assert out.count(HEADING) == 1  # only the email item has an entry in the sample
    assert f"Wording file: {SAMPLE} (as of 2026-12-05" in out


def test_found_items_get_no_wording(capsys):
    _, plain, _ = run(capsys, str(ROOT / EXAMPLES[0]), "--country", "jp")
    _, with_file, _ = run(capsys, str(ROOT / EXAMPLES[0]), "--country", "jp", "--wording", str(SAMPLE))
    assert HEADING not in with_file  # the sample's jp item (phone) is found on this page
    assert [line for line in with_file.splitlines() if not line.startswith("Wording file: ")] == plain.splitlines()


def test_json_output_carries_wording(capsys):
    code, out, _ = run(capsys, DE_PAGE, "--country", "de", "--json", "--wording", str(SAMPLE))
    assert code == 0
    report = json.loads(out)
    assert report["wording"]["as_of"] == "2026-12-05"
    items = {item["id"]: item for item in report["countries"][0]["items"]}
    assert items["email"]["example_wording"] == [
        {"lang": "de", "text": "E-Mail: [E-Mail-Adresse]", "source": "https://www.gesetze-im-internet.de/ddg/__5.html"}
    ]
    assert items["email"]["wording_note"]
    assert items["name_address"]["example_wording"] == []
    assert items["name_address"]["wording_note"] is None


@pytest.mark.parametrize("extra", [[], ["--json"], ["--full"]])
def test_without_the_option_nothing_is_added(capsys, extra):
    _, out, _ = run(capsys, DE_PAGE, "--country", "de,eu", *extra)
    assert "Example wording" not in out
    assert "example_wording" not in out and "wording_note" not in out and "Wording file" not in out


BAD_FILES = [
    ("unknown-country", 'as_of = "2026-12-05"\n\n[[wording]]\ncountry = "zz"\nitem = "email"\nlang = "de"\n'
     'text = "x"\n', ["entry 1 (line 3)", "country", "zz"]),
    ("unknown-item", 'as_of = "2026-12-05"\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = "x"\n'
     '[[wording]]\ncountry = "de"\nitem = "fax"\nlang = "de"\ntext = "x"\n', ["entry 2 (line 7)", "item", "fax"]),
    ("missing-text", 'as_of = "2026-12-05"\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\n',
     ["entry 1 (line 2)", "missing field 'text'"]),
    ("wrong-type", 'as_of = "2026-12-05"\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = 3\n',
     ["entry 1 (line 2)", "'text'", "string"]),
    ("date-not-quoted", 'as_of = 2026-12-05\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = "x"\n',
     ["as_of", "string"]),
    ("no-as-of", '[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = "x"\n', ["missing 'as_of'"]),
    ("unknown-field", 'as_of = "2026-12-05"\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = "x"\n'
     'price = "1"\n', ["entry 1 (line 2)", "unknown field 'price'"]),
    ("invented-source", 'as_of = "2026-12-05"\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = "x"\n'
     'source = "https://example.com/"\n', ["entry 1 (line 2)", "'source'"]),
    ("two-line-note", 'as_of = "2026-12-05"\n[[wording]]\ncountry = "de"\nitem = "email"\nlang = "de"\ntext = "x"\n'
     'note = """a\nb"""\n', ["entry 1 (line 2)", "'note'", "one line"]),
    ("toml-syntax", 'as_of = "2026-12-05"\n[[wording]\n', ["not valid TOML", "line 2"]),
]


@pytest.mark.parametrize(("text", "expected"), [(t, e) for _, t, e in BAD_FILES], ids=[n for n, _, _ in BAD_FILES])
def test_bad_wording_file_is_rejected(capsys, tmp_path, text, expected):
    code, out, err = run(capsys, DE_PAGE, "--country", "de", "--wording", write(tmp_path, text))
    assert code == 2
    assert out == ""
    assert len(err.strip().splitlines()) == 1 and "Traceback" not in err
    assert err.startswith("sellernotice: error: wording file ")
    for part in expected:
        assert part in err


def test_missing_wording_file(capsys, tmp_path):
    code, _, err = run(capsys, DE_PAGE, "--country", "de", "--wording", str(tmp_path / "nope.toml"))
    assert code == 2
    assert "wording file" in err and "could not be read" in err


def file_strings(path):
    """Everything in the wording file that is user data (seller-facing sample text, notes, sources)."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    strings = set()
    for entry in data["wording"]:
        strings.update(entry["text"].strip("\n").splitlines())
        strings.update(entry[key] for key in ("note", "source") if key in entry)
    return sorted(strings, key=len, reverse=True)


def wording_files():
    return [SAMPLE] + ([PACK] if PACK.is_file() else [])


@pytest.mark.parametrize("path", wording_files(), ids=lambda p: p.name)
@pytest.mark.parametrize("example", EXAMPLES)
def test_our_fixed_strings_have_no_banned_words(capsys, path, example):
    strings = file_strings(path)
    for code in PACK_COUNTRIES:
        _, out, err = run(capsys, str(ROOT / example), "--country", code, "--full", "--wording", str(path))
        for text in strings:
            out = out.replace(text, "")
        assert banned_words(out + err) == [], f"{example} {code}"
        _, out, _ = run(capsys, str(ROOT / example), "--country", code, "--json", "--wording", str(path))
        report = json.loads(out)
        for item in report["countries"][0]["items"]:
            del item["example_wording"], item["wording_note"]
        assert banned_words(json.dumps(report, ensure_ascii=False)) == [], f"{example} {code} json"


@pytest.mark.skipif(not PACK.is_file(), reason="the paid pack is not in the repository")
def test_pack_covers_every_item_of_the_five_checked_rule_sets(capsys):
    data = tomllib.loads(PACK.read_text(encoding="utf-8"))
    seen = {(e["country"], e["item"], e["lang"]) for e in data["wording"]}
    assert len(seen) == len(data["wording"])
    expected = {(code, item["id"], lang) for code, langs in PACK_COUNTRIES.items()
                for item in load_rule(code)["items"] for lang in langs}
    assert seen == expected
    # the tool accepts the whole file
    code, _, err = run(capsys, DE_PAGE, "--country", "de", "--wording", str(PACK))
    assert code == 0, err


def test_ssl_certificate_error_adds_a_hint(capsys, monkeypatch):
    def broken(*_args):
        raise URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: unable to get local issuer"))

    monkeypatch.setattr(fetch, "_download", broken)
    code, _, err = run(capsys, "https://shop.example.com/", "--country", "jp")
    assert code == 2
    lines = err.strip().splitlines()
    assert len(lines) == 2 and "Traceback" not in err
    assert "certificate verify failed" in lines[0]
    assert lines[1] == "hint: save the page from your browser and pass the file instead"


def test_other_connection_errors_get_no_hint(capsys, monkeypatch):
    def broken(*_args):
        raise URLError(ConnectionRefusedError("refused"))

    monkeypatch.setattr(fetch, "_download", broken)
    _, _, err = run(capsys, "https://shop.example.com/", "--country", "jp")
    assert "hint:" not in err
