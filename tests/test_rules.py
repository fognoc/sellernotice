import re

import pytest

from sellernotice.detect import cnpj_cpf_ok
from sellernotice.rules import (
    CONFIDENCES,
    ITEM_KEYS,
    ORDER,
    RULE_KEYS,
    RULE_STATUSES,
    SOURCE_STATUSES,
    available_codes,
    load_rule,
)


def test_all_planned_countries_are_shipped():
    assert available_codes() == ORDER


@pytest.mark.parametrize("code", ORDER)
def test_rule_file_is_complete(code):
    rule = load_rule(code)
    for key in RULE_KEYS:
        assert rule.get(key), f"{code}: missing {key}"
    assert rule["code"] == code
    assert rule["status"] in RULE_STATUSES
    assert rule["checked"] == "2026-12-05"
    ids = [item["id"] for item in rule["items"]]
    assert len(ids) == len(set(ids)), f"{code}: duplicate item ids"


@pytest.mark.parametrize("code", ORDER)
def test_items_have_required_fields(code):
    for item in load_rule(code)["items"]:
        where = f"{code}/{item.get('id')}"
        for key in ITEM_KEYS:
            assert item.get(key), f"{where}: missing {key}"
        assert item["source_url"].startswith("https://"), where
        assert item["source_status"] in SOURCE_STATUSES, where
        assert item["confidence"] in CONFIDENCES, where
        assert item["detect"]["keywords"], where
        if "pattern" in item["detect"]:
            re.compile(item["detect"]["pattern"])


def test_draft_rules_carry_their_source_level():
    for code in ("kr", "in", "us-ca"):
        rule = load_rule(code)
        assert rule["status"].startswith("draft")
        assert all(item["source_status"] != "primary" for item in rule["items"])


def test_unknown_country_code_is_an_input_error():
    from sellernotice.page import InputError

    with pytest.raises(InputError):
        load_rule("zz")
    with pytest.raises(InputError):
        load_rule("../jp")


def test_cnpj_and_cpf_check_digits():
    assert cnpj_cpf_ok("11.222.333/0001-81")
    assert not cnpj_cpf_ok("11.222.333/0001-82")
    assert cnpj_cpf_ok("529.982.247-25")
    assert not cnpj_cpf_ok("111.111.111-11")
