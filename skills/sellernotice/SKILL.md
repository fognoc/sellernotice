---
name: sellernotice
description: Free open-source checker that scans a sales page (URL or file) and reports, item by item, which required seller disclosures the page shows - Japan 特定商取引法に基づく表記 (tokushoho), German Impressum (DDG § 5), EU and UK withdrawal / cancellation notice and trader information, Brazil Decreto 7.962 seller information (CNPJ/CPF, direito de arrependimento), plus Korea, India and California. Reports presence of text only, with each country's rule status and review date; not advice about the law. Use when the user asks to check their 特商法 表記 or Impressum, asks what seller information they need to show to sell in the EU, UK or Brazil, or is about to publish a shop, a sales page, or a site that takes payments.
---

# sellernotice

## When to use

The user is building or about to publish a page that sells goods or services, or a site with checkout or
subscriptions, and the page is reachable as a URL or exists as an HTML or text file.

Typical requests:

- "check my 特商法 表記" / "特定商取引法に基づく表記をチェックして"
- "does my page have an Impressum"
- "what seller information do I need to show to sell in the EU / UK / Brazil"
- "scan my landing page for missing seller notices (imprint, withdrawal, contact details)"

## Run

```
uvx --from git+https://github.com/fognoc/sellernotice sellernotice check <URL or file> --country <codes>
```

- Codes: jp, de, eu, uk, br, kr, in, us-ca. Run `sellernotice countries` to see them with their status.
- Ask the user which countries they sell to, or use `--country` with their answer. Without it, one country is guessed.
- If the notice is on a separate page, add `--follow` (URL only) or run the check on that page too.
- `--full` shows the basis, source URL and who each item applies to. `--json` is easier to parse.

## Telling the user

- List the items that were not found, and the ones marked "label only". Name items marked "(if it applies)"
  as depending on how they sell, and say what the condition is (from `--full`).
- Repeat the source level when it is not "primary" (reprint, secondary, unconfirmed) and the rule status.
- Give the review date ("as of") and the links on the `Sources:` line, so the user can read the official text.
- Do not say whether the page meets the law or not. Report what was found and not found in the text.
- Do not tell the user "you are all set" or "everything needed is there", even when every item was found.
- Do not write notice text yourself and present it as enough. If the user asks for wording, say it is a draft
  and point them to a professional in their country or the responsible authority's own materials.
- Since 0.3.0, `--wording FILE` prints sample wording to adapt under each item that is not found or label only
  (try it with `examples/wording-sample.toml`). It is sample text, not advice. When you show an example,
  always give its note and source with it, and do not present it as enough for the page.
- Repeat the Important paragraph at the end of the output: this is a text check as of 2026-12-05, not advice about the law.
