---
name: sellernotice
description: Check a sales page for the seller notice items a country asks online sellers to show (seller name, address, contact, prices, returns, and so on). Use when the user is about to publish a shop, a sales page, or a site that takes payments.
---

# sellernotice

## When to use

The user is building or about to publish a page that sells goods or services, or a site with checkout or
subscriptions, and the page is reachable as a URL or exists as an HTML or text file.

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
- Do not say whether the page meets the law or not. Report what was found and not found in the text.
- Do not tell the user "you are all set" or "everything needed is there", even when every item was found.
- Do not write notice text yourself and present it as enough. If the user asks for wording, say it is a draft
  and point them to a professional in their country or the responsible authority's own materials.
- Repeat the Important paragraph at the end of the output: this is a text check as of 2026-12-05, not advice about the law.
