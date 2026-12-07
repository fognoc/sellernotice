# sellernotice

sellernotice is a free, open-source (MIT) checker that scans a sales page (a URL or a file) and reports, item by
item, which required seller disclosures the page shows: Japan 特定商取引法に基づく表記 (tokushoho), the German
Impressum (DDG § 5), EU and UK withdrawal / cancellation notice and trader information, Brazil Decreto 7.962
seller information (CNPJ/CPF, direito de arrependimento), plus South Korea, India and California.

日本語: 販売ページ（URL またはファイル）を読み、特定商取引法に基づく表記など各国が求める売り手の表示項目が載っているかを、項目ごとに報告する無料のオープンソースの点検ツールです。

> This tool checks whether certain words and number patterns appear in the text of a page. It is not advice about the law.
> The item lists come from research dated 2026-12-05, and each rule set says how its sources were checked
> (primary text, reprint, secondary source, or unconfirmed). Confirm what applies to you with a professional
> in your country or with the responsible authority's own materials.

Many countries ask people who sell online to show certain details on their site: who the seller is, an address,
a way to contact them, prices, how returns or cancellations work, and so on. `sellernotice` reads one page (a URL,
an HTML file or a text file) and reports, item by item for the countries you choose, whether each detail was
**found** or **not found**, or whether the text alone does not show it. It is meant for people who build a shop
or a paid service quickly, often with an AI coding tool, and want a list of what to look at before going live.

## Run it

With [uv](https://docs.astral.sh/uv/) (no install needed):

```
uvx sellernotice check https://shop.example.com/notice --country jp
```

Or from a clone:

```
git clone https://github.com/fognoc/sellernotice
cd sellernotice
uv run sellernotice check examples/de-incomplete.html --country de
```

Or install it as a Claude Code plugin (Claude Code 2.1.275 or later):

```
/plugin install sellernotice --marketplace fognoc/sellernotice
```

Python 3.11 or newer. Standard library only.

Options for `check`:

| Option | What it does |
|---|---|
| `--country jp,de` | Countries to check (codes below). Without it, one country is guessed from the page language, script or a few words, and the output says so. `us-ca` is never guessed. |
| `--full` | Also show, per item, the basis, the source URL, who it applies to, and the text that was seen. |
| `--json` | JSON output. |
| `--follow` | For a URL: also read up to 3 linked notice pages (Impressum, privacy, terms and similar) on the same host and port. |
| `--strict` | Exit with 1 if an item needed by every seller (not marked `(if it applies)`) is not found or label only. |
| `--wording FILE` | Under each item that is not found or label only, show example wording from a wording file (see below). Without it, the output is unchanged. |
| `--debug` | Show full details when something goes wrong. |

Exit codes: `0` the check ran (even if items are not found), `1` only with `--strict` as above,
`2` the input could not be read or fetched (one line on stderr).

`sellernotice countries` lists the supported countries and how their rules were checked.

## Example output

The German example page in `examples/` leaves out two Impressum items on purpose:

<!-- example-output:start -->
```text
$ sellernotice check examples/de-incomplete.html --country de
Read: examples/de-incomplete.html (file, 296 characters of text)
Note: Germany's rule set here covers the Impressum only. For withdrawal and pre-contract information, add eu: --country de,eu
Country: de - Germany, given with --country
Rules: Digital Services Act (DDG) Section 5, provider identification (Impressum)
Rule status: primary source opened; wording confirmed from a summary, not word for word, as of 2026-12-05
Sources: https://www.gesetze-im-internet.de/ddg/__5.html

  STATUS                  CONF    SOURCE      ITEM
  found                   medium  primary     Name and postal address
  not found               medium  primary     Company form and authorised representative (companies)  (if it applies)
  not found               medium  primary     Email address (fast electronic contact)
  found                   high    primary     Commercial register and register number  (if it applies)
  found                   high    primary     VAT ID (USt-IdNr.) or business ID  (if it applies)
  not found               low     primary     Supervisory authority  (if it applies)
  not found               low     primary     Regulated profession: chamber, title, professional rules  (if it applies)
  not found               low     primary     Notice of winding-up or liquidation  (if it applies)
Summary: 3 found, 0 label only, 0 mentioned, 0 omitted with statement, 5 not found (4 of them only if they apply) (counts of text matches, not a statement about the law)
"label only" = label found, value not recognized. "mentioned" = a heading or keyword was seen, but the text does not show whether the details are complete.
CONF = how sure the text match is (high: matched by shape; low: guessed from headings). SOURCE = how the rule text was checked.
(if it applies) = only some sellers need this item; see --full.
For items marked not found or label only, check that your page states them in plain text.

Links that may lead to a notice page (not read; for a URL, --follow reads up to 3 on the same site):
  Datenschutz -> /datenschutz
  AGB -> /agb

Important: this checks whether words and patterns appear in the text. It is not advice about the law.
The item lists come from research dated 2026-12-05; each rule set says how its sources were checked.
Confirm what applies to you with a professional in your country or the responsible authority's own materials.
```
<!-- example-output:end -->

What the states mean:

| State | Meaning |
|---|---|
| found | A value of the expected shape (phone number, postcode, register number, ...) was seen on the same line as the item's label or the next line (the next line only when the label is not inside a sentence that goes on after it). A few shapes (a German street with house number next to a postcode) also count without a label, with medium CONF. |
| label only | The label was seen, but no value of the expected shape on that line or the next. |
| mentioned | For items that have no fixed shape (returns policy, payment method, ...): a heading or keyword was seen, but the text does not show whether the details are complete. For withdrawal, returns and cancellation, set phrases ("right of withdrawal", "Widerrufsrecht", ...) and common wordings ("you can cancel within 14 days", "returns accepted within 30 days") count, in a sentence that is not about the past and not about something else such as cookie consent; a period such as "14 days" in that sentence is shown with `--full`. |
| omitted with statement | Japan only: the address or phone number is not shown, and a disclosure-on-request statement was found near this item (within about 200 characters after its label, with the words for request, disclosure and "without delay"). The meaning of the sentence is not read, so CONF is medium. |
| not found | Nothing for the item was seen. |

The other columns:

- **CONF** is how sure the text match is: `high` means the value was matched by its shape (phone, email,
  postcode with place, register number, price) and appears only with `found`; `medium` means a keyword plus a
  looser check; `low` means it was guessed from headings.
- **SOURCE** is how the rule text behind the item was checked in the research: `primary` (the official text),
  `reprint` (a copy of the text on another site), `secondary` (summaries or commentary), `unconfirmed`.
- **(if it applies)** marks items that only some sellers or some ways of selling need. `--full` shows the condition.

## Example wording (`--wording`)

`--wording FILE` reads a wording file and prints, under every item of a checked country that is
`not found` or `label only`, a block headed `Example wording (adapt it; placeholders in [brackets]):` with the
example lines, the source link and a note. Items with no entry in the file get nothing extra. A line near the
top names the file and its "as of" date. With `--json`, each item carries `example_wording` (a list of
`lang`, `text`, `source`) and `wording_note`, and the report carries `wording` (file, as of, entry count).

Try it with the free sample, which has 13 entries (jp 3, de 2, uk 2, br 2, and eu 4: two items in English and German):

```
uv run sellernotice check examples/de-incomplete.html --country de --wording examples/wording-sample.toml
```

File format (TOML):

```toml
as_of = "2026-12-05"

[[wording]]
country = "de"          # rule file code: jp, de, eu, uk, br, ...
item = "email"          # the item id in sellernotice/rules/<code>.toml
lang = "de"             # two-letter language code
text = '''
E-Mail: [E-Mail-Adresse]
'''
note = "One line: when the item applies or what to adapt."     # optional
source = "https://www.gesetze-im-internet.de/ddg/__5.html"     # optional; must be the item's source_url
```

A country can have one entry per item and language. A file that does not follow this format (unknown country
or item id, missing or empty field, a field that is not a string, a `source` that is not the item's
`source_url` in the rule file, a note longer than one line) stops the run with exit code 2 and one line that
names the entry, its line and the field.

The example wording is sample text for you to adapt to your own business. It is not advice about the law, and
it does not say whether a page meets any rule.

### Wording pack (paid, optional)

The wording pack is a separate wording file with 79 entries for every item of the five rule sets that are not
drafts: 64 items, one entry each, except that each EU item has two (English and German). jp (17 entries,
Japanese), de (8, German), eu (30: English and German for each of 15 items), uk (15, English) and br
(9, Portuguese), as of 2026-12-05. Each entry has [bracketed] placeholders for every fact, the source link from
the rule file, and a note where the research was based on a summary or could not confirm a point. For eu, the
source link goes to the whole directive, and the note names the article (for example Directive 2011/83/EU
Art. 6(1)(g)). The German withdrawal wording is a short notice, not Germany's official model notice
(Muster-Widerrufsbelehrung, EGBGB Anlage 1). The free tool reports which items a page shows; it does not write wording. It is sample text to adapt, not advice. kr, in and us-ca
are not included, because their rule sets are drafts built from reprints or secondary sources.
Price: 3 US dollars, one-time payment, no updates, sold through Creem (the seller of record), refund within 14 days:
https://sellernotice.fognoc.com/#wording-pack

A second product, the wording pack with updates, costs 6 US dollars, one-time payment, with no renewal. It is the
same file, plus every update of it published in the 12 months after purchase. The rule sources are reviewed once a
month; when a rule changes, the wording is corrected and the new file replaces the download. Buyers download it again
from their Creem customer portal, linked from the purchase email. Some months have no update. No update emails are
promised.

## Countries

| Code | Rules | Items | Status (as of 2026-12-05) |
|---|---|---|---|
| jp | Japan: Act on Specified Commercial Transactions Art. 11, Ordinance Art. 23 and 25 | 17 | checked against the primary text |
| de | Germany: DDG Section 5 (Impressum) | 8 | primary source opened; wording confirmed from a summary, not word for word |
| eu | EU shared rules: Directive 2000/31/EC Art. 5, Directive 2011/83/EU Art. 6, 9, 11a | 15 | primary source opened; wording confirmed from a summary, not word for word (the withdrawal button item rests on secondary sources) |
| uk | UK: E-Commerce Regulations 2002 reg. 6, Consumer Contracts Regulations 2013 Sch. 2 | 15 | primary source opened; wording confirmed from a summary, not word for word (the 14-day item is unconfirmed) |
| br | Brazil: Decreto 7.962/2013 | 9 | primary source opened; wording confirmed from a summary, not word for word |
| kr | South Korea: Act on Consumer Protection in Electronic Commerce | 10 | draft: from reprints or secondary sources |
| in | India: Consumer Protection (E-Commerce) Rules, 2020 | 9 | draft: from reprints or secondary sources |
| us-ca | California: privacy policy (CalOPPA) and auto-renewal terms. Not an operator notice. | 5 | draft: from reprints or secondary sources |

In the output, each country block names the rules, the rule status with its review date ("as of"), and a
`Sources:` line with the links to the official texts behind its items. For kr and in the link is the
official site's top page, and for us-ca it is a reprint, because the official text could not be retrieved.
`--full` shows the source link for each item.

For a seller in an EU member state, add `eu` to the country's own code (for example `--country de,eu`): the `de` set covers the Impressum only, and withdrawal and pre-contract information are in `eu`.

What the rule statuses mean:

- **checked against the primary text**: the official text was opened and the items were checked against it.
- **primary source opened; wording confirmed from a summary, not word for word**: the official text was opened,
  but its wording was read through a summary, so details may differ from the exact text.
- **draft: from reprints or secondary sources**: the official text could not be opened; the items come from
  copies on other sites or from commentary.

Each item also carries its own source level (`primary`, `reprint`, `secondary`, `unconfirmed`), shown in the
SOURCE column.

## What it looks at, and what it does not

It looks at:

- the visible text of the page (script and style content is skipped), including addresses in `mailto:` and `tel:` links;
- labels and keywords in the country's language and in English, and value shapes such as phone numbers,
  email addresses, postcodes, German register numbers (HRB), German VAT IDs (DE + 9 digits),
  Brazilian CNPJ/CPF (with check digits), Korean business registration numbers and Indian GSTINs;
- links whose text looks like a notice, privacy or terms page. They are listed, not read, unless you add `--follow`.

It does not:

- decide whether an item applies to you (items marked `(if it applies)` depend on how you sell);
- check that what is written is correct, complete or up to date;
- contact anything other than the URL you give (see the next section).

## What it contacts

- Only `http://` and `https://` addresses or local files are read. Other schemes (`file:`, `ftp:`, `data:`,
  `javascript:`) are refused. The HTTP client has no ftp, file or data handlers.
- One GET per page, User-Agent `sellernotice/0.3`. Each network step waits at most 15 seconds, each page at
  most 30 seconds in total, and at most 5 MB of a page is read.
- Only public addresses are read. If a host name resolves to a loopback, private, link-local or other non-public
  address (`127.0.0.1`, `10.x`, `192.168.x`, `169.254.x`, `::1`, ...), nothing is fetched and the run stops with
  exit code 2. This is checked for every connection, redirects included, and the connection goes only to the
  addresses that were checked. Through a proxy, the host name is checked before the proxy is asked.
- Addresses with a user name or password (`http://user:pw@host/`) are not read. Messages show addresses
  without user names, passwords or query strings.
- Redirects are followed only on the same host name and port as the address you gave (an upgrade from http
  to https on the same host is allowed), at most 5 times. For the address you gave, one more case is followed:
  the same name with or without a leading `www.` (`example.com` to `www.example.com` or back), on default
  ports, with the same scheme or an upgrade to https. Any other redirect to another host or port fetches
  nothing there: the run stops with exit code 2 and tells you the address to give directly.
- Linked pages are listed, not read. With `--follow`, up to 3 linked notice pages on the same host name and
  port are read, within 90 seconds for the whole run. If one of them redirects to another site, it is not
  followed, and the output says "A redirect to another site was not followed: <host>".
- System proxy settings from environment variables are used as usual.

## Limits

- Text drawn later by JavaScript is not seen. If the page has very little readable text, the output says so.
- Text inside images is not read.
- Notices on another page are only read with `--follow` (URL input only).
- It checks whether items appear, not whether their content is right.
- Keyword and shape matching can miss unusual wording and can match the wrong thing. The `--full` output shows
  the text that was seen for each item, so you can look for yourself.

## Fixing or adding rules

Rules live in `sellernotice/rules/<code>.toml`, one file per country or region. Each item has `id`, `label`,
`basis`, `source_url`, `source_status`, `applies`, `confidence`, and a `detect` table with `keywords` and an
optional `pattern`. An optional `not_in_sentence` list of patterns drops a keyword whose sentence is about
something else (for example a data protection authority for the supervisory authority item). Withdrawal, returns and cancellation items name the languages they read with
`phrase_languages`; the wording for each language is in `sellernotice/rules/_phrases.toml`, so a fix there
reaches every country that reads that language. If an item is wrong, out of date, or missing, please edit the TOML and send a pull request
with the source you checked (a link to the official text if possible) and the date.

## Files

| File | Role |
|---|---|
| `pyproject.toml` | Package settings, lint (ruff) and test (pytest) settings |
| `.github/workflows/release.yml` | Publishes to PyPI when a version tag is pushed (no API token stored) |
| `README.md` | This file |
| `LICENSE` | MIT license |
| `.gitignore` | Files kept out of the repository |
| `sellernotice/__init__.py` | Version and shared limits |
| `sellernotice/__main__.py` | Lets `python -m sellernotice` run the CLI |
| `sellernotice/cli.py` | Command line entry point and text/JSON output |
| `sellernotice/page.py` | Reads files, decodes bytes, pulls text, language and links out of HTML |
| `sellernotice/fetch.py` | Fetches a URL with urllib and picks same-host links for `--follow` |
| `sellernotice/detect.py` | Decides each item's state; guesses the country |
| `sellernotice/rules.py` | Loads the rule files |
| `sellernotice/wording.py` | Reads and checks a wording file for `--wording` |
| `sellernotice/rules/*.toml` | Items per country: jp, de, eu, uk, br, kr, in, us-ca |
| `sellernotice/rules/_phrases.toml` | Plain wording for withdrawal, returns and cancellation, one list per language, shared by every country that reads that language |
| `examples/jp-complete.html` | Made-up Japanese page with all items |
| `examples/jp-individual.html` | Made-up Japanese page of an individual seller who discloses address and phone on request |
| `examples/de-incomplete.html` | Made-up German Impressum with two items left out |
| `examples/wording-sample.toml` | Free sample wording file (13 entries: jp, de, eu, uk, br) for `--wording` |
| `pack/wording-full.toml` | The paid wording pack; kept out of the repository (`.gitignore`) |
| `skills/sellernotice/SKILL.md` | Instructions for AI coding tools |
| `.claude-plugin/plugin.json` | Claude Code plugin manifest (the skill as a plugin) |
| `.claude-plugin/marketplace.json` | Lets `/plugin install` find the plugin in this repository |
| `docs/index.html` | Project page (https://sellernotice.fognoc.com/) |
| `docs/ja/index.html` | Japanese project page |
| `docs/de/index.html` | German project page |
| `docs/pt-br/index.html` | Brazilian Portuguese project page |
| `docs/check-seller-notice.html` | Article: which seller details a shop shows in the EU, UK and Japan, a manual checklist, and the tool |
| `docs/ja/tokushoho-check.html` | Japanese article: checking a 特定商取引法に基づく表記 page by hand and with the tool |
| `docs/llms.txt` | Short plain-text summary of the project for AI assistants |
| `docs/CNAME` | Custom domain of the project page (sellernotice.fognoc.com) for GitHub Pages |
| `docs/robots.txt` | Tells search engines where the sitemap is |
| `docs/sitemap.xml` | List of the site pages for search engines |
| `docs/595bd1e671b7565d4aae759f5be4f04d.txt` | IndexNow key file (lets the site notify search engines of changes) |
| `docs/terms.html` | Terms of Service for the paid wording pack |
| `docs/privacy.html` | Privacy Policy for the tool, the project page and the wording pack |
| `tests/test_rules.py` | Rule files are complete and well formed |
| `tests/test_examples.py` | Expected states for the example pages |
| `tests/test_inputs.py` | Broken inputs give the promised exit codes and no traceback |
| `tests/test_fetch.py` | URL input against a local test server |
| `tests/test_wording.py` | Wording rules, and that the example above matches a real run |
| `tests/test_wording_file.py` | `--wording` output and file checks, pack coverage, the SSL hint |

## License

MIT. See `LICENSE`.
