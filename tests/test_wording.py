"""Words the tool must not use, and the README example must match a real run."""

import re
from pathlib import Path

import pytest

from sellernotice.cli import main
from sellernotice.rules import ORDER

ROOT = Path(__file__).resolve().parent.parent
BANNED = re.compile(
    r"\b(complian\w*|legal\w*|violat\w*|illegal\w*|pass|passe[sd]|passing|fail\w*|guarantee\w*|safe|safely)\b",
    re.I,
)
URL = re.compile(r"https?://\S+")  # source URLs are quoted as they are (eur-lex has /legal-content/)
EXAMPLES = ["examples/jp-complete.html", "examples/jp-individual.html", "examples/de-incomplete.html"]


def banned_words(text):
    return sorted({m.group(0) for m in BANNED.finditer(URL.sub("", text))})


def output_of(capsys, args):
    main(args)
    out = capsys.readouterr()
    return out.out + out.err


@pytest.mark.parametrize("example", EXAMPLES)
@pytest.mark.parametrize("extra", [[], ["--full"], ["--json"], ["--full", "--strict"]])
def test_check_output_has_no_banned_words(capsys, example, extra):
    for code in ORDER:
        text = output_of(capsys, ["check", str(ROOT / example), "--country", code, *extra])
        assert banned_words(text) == [], f"{example} {code} {extra}"


def test_countries_and_errors_have_no_banned_words(capsys):
    texts = [
        output_of(capsys, ["countries"]),
        output_of(capsys, ["countries", "--json"]),
        output_of(capsys, ["check", "no-such-file.html"]),
        output_of(capsys, ["check", "ftp://example.com/"]),
        output_of(capsys, ["check", str(ROOT / "examples/jp-complete.html"), "--country", "zz"]),
    ]
    for text in texts:
        assert banned_words(text) == []


@pytest.mark.parametrize("name", ["README.md", "skills/sellernotice/SKILL.md"])
def test_docs_have_no_banned_words(name):
    assert banned_words((ROOT / name).read_text(encoding="utf-8")) == []


def test_readme_example_matches_a_real_run(capsys, monkeypatch):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = re.search(r"<!-- example-output:start -->\n```text\n\$ (.+?)\n(.*?)```\n<!-- example-output:end -->",
                      readme, re.S)
    assert block, "README example block not found"
    command, expected = block.group(1), block.group(2)
    args = command.split()
    assert args[0] == "sellernotice"
    monkeypatch.chdir(ROOT)
    main(args[1:])
    assert capsys.readouterr().out == expected


def test_disclaimer_at_the_end_and_top_of_readme(capsys):
    out = output_of(capsys, ["check", str(ROOT / EXAMPLES[0]), "--country", "jp"])
    assert out.rstrip().splitlines()[-3].startswith("Important: this checks whether words and patterns appear")
    readme_top = (ROOT / "README.md").read_text(encoding="utf-8")[:1500]
    assert "not advice about the law" in readme_top
    assert "2026-12-05" in readme_top
