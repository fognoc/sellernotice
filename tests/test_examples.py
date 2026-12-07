import json
from pathlib import Path

import pytest

from sellernotice.cli import main
from sellernotice.rules import ORDER

ROOT = Path(__file__).resolve().parent.parent
SUMMARY_STATUS = "primary source opened; wording confirmed from a summary, not word for word"


def run_json(capsys, *args):
    assert main(["check", *args, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    return report, {item["id"]: item["status"] for item in report["countries"][0]["items"]}


def test_jp_complete_page(capsys):
    _, status = run_json(capsys, str(ROOT / "examples/jp-complete.html"), "--country", "jp")
    assert "not found" not in status.values()
    for item_id in ("price", "address", "phone", "email"):
        assert status[item_id] == "found", item_id
    assert status["seller_name"] == "mentioned"


def test_jp_individual_page_with_disclosure_on_request(capsys):
    _, status = run_json(capsys, str(ROOT / "examples/jp-individual.html"), "--country", "jp")
    assert status["address"] == "omitted with statement"
    assert status["phone"] == "omitted with statement"
    assert status["seller_name"] == "mentioned"
    assert status["email"] == "found"
    assert status["price"] == "found"


def test_de_page_with_two_impressum_items_missing(capsys):
    report, status = run_json(capsys, str(ROOT / "examples/de-incomplete.html"))
    assert report["countries"][0]["code"] == "de"
    assert "guessed" in report["countries"][0]["chosen_by"]
    assert status["email"] == "not found"
    assert status["representative"] == "not found"
    for item_id in ("name_address", "register", "vat_id"):
        assert status[item_id] == "found", item_id


def test_script_text_is_not_read(capsys):
    report, _ = run_json(capsys, str(ROOT / "examples/jp-complete.html"), "--country", "jp")
    evidence = " ".join(item["evidence"] for item in report["countries"][0]["items"])
    assert "999-9999" not in evidence


def test_links_to_other_pages_are_reported_not_fetched(capsys):
    report, _ = run_json(capsys, str(ROOT / "examples/de-incomplete.html"))
    assert {"text": "Datenschutz", "href": "/datenschutz"} in report["links_not_read"]


@pytest.mark.parametrize(
    ("text", "code"),
    [("お問い合わせ", "jp"), ("고객센터", "kr"), ("CNPJ 0", "br")],
)
def test_country_is_guessed_from_script_or_words(capsys, tmp_path, text, code):
    path = tmp_path / "page.txt"
    path.write_text(text, encoding="utf-8")
    report, _ = run_json(capsys, str(path))
    assert report["countries"][0]["code"] == code
    assert "guessed" in report["countries"][0]["chosen_by"]


@pytest.mark.parametrize("code", ORDER)
def test_default_output_fits_in_40_lines(capsys, code):
    assert main(["check", str(ROOT / "examples/jp-complete.html"), "--country", code]) == 0
    assert len(capsys.readouterr().out.splitlines()) <= 40


def test_strict_exit_code(capsys, tmp_path):
    assert main(["check", str(ROOT / "examples/de-incomplete.html"), "--strict"]) == 1
    assert main(["check", str(ROOT / "examples/jp-complete.html"), "--country", "jp", "--strict"]) == 0
    # only items marked "(if it applies)" are not found here
    assert main(["check", str(ROOT / "examples/jp-individual.html"), "--country", "jp", "--strict"]) == 0
    page = (ROOT / "examples/jp-complete.html").read_text(encoding="utf-8")
    label_only = tmp_path / "label-only.html"
    label_only.write_text(page.replace("000-0000-0000", "-"), encoding="utf-8")
    assert main(["check", str(label_only), "--country", "jp", "--strict"]) == 1
    capsys.readouterr()


def check_text(capsys, tmp_path, code, text):
    path = tmp_path / "page.txt"
    path.write_text(text, encoding="utf-8")
    report, status = run_json(capsys, str(path), "--country", code)
    items = {i["id"]: i for i in report["countries"][0]["items"]}
    return status, items


# Unrelated sentences that happen to contain a keyword: the value must not be "found".
COUNTER_EXAMPLES = [
    ("jp", "phone", "電話受付: 2026-12-05 から 3 日間休止します"),
    ("jp", "address", "住所変更のご連絡は 15000 件を超えました"),
    ("jp", "price", "価格は 2026年12月に改定予定です"),
    ("jp", "phone", "電話番号\n注文番号 0120 件、在庫 3000 個"),
    ("de", "name_address", "Adresse: 20 Mitarbeiter betreuen 15000 Kunden"),
    ("de", "name_address", "Anbieter von 12345 Produkten"),
    ("de", "vat_id", "USt-IdNr. folgt im Dezember 2025"),
    ("de", "email", "Kontakt: wir antworten in 24 Stunden"),
    ("eu", "address", "Address: we have 12000 Customers"),
    ("eu", "phone", "Phone support opens 2026-01-05"),
    ("eu", "total_price", "Total: 3 items in your cart"),
    ("uk", "address", "Address book export: 2024 entries"),
    ("uk", "register", "Company number of employees: 120"),
    ("uk", "vat_number", "VAT number will be added later (2026)"),
    ("br", "name_cnpj", "CNPJ: em breve. Pedido 12.345.678/0001-00"),
    ("br", "address", "Endereço de entrega: 12345678 itens"),
    ("br", "contact", "Contato: responderemos em 2 dias"),
    ("kr", "phone", "전화 상담은 2026-01-05 부터"),
    ("kr", "business_reg_no", "사업자등록번호 발급 예정 (2026년)"),
    ("kr", "email", "이메일 문의는 받지 않습니다"),
    ("in", "address", "Address: we serve 120000 customers across 28 states"),
    ("in", "phone", "Customer care: call us on weekdays, 9 to 6, ticket 1234567890"),
    ("in", "gstin", "GSTIN registration in progress since 2025"),
    ("us-ca", "privacy_effective_date", "Effective date of the sale: soon"),
    ("us-ca", "privacy_effective_date", "Last updated by 3 people"),
    ("us-ca", "privacy_effective_date", "Last revised: see below"),
]


@pytest.mark.parametrize(("code", "item_id", "text"), COUNTER_EXAMPLES,
                         ids=[f"{c}-{i}-{n}" for n, (c, i, _) in enumerate(COUNTER_EXAMPLES)])
def test_keyword_in_unrelated_sentence_is_not_found(capsys, tmp_path, code, item_id, text):
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] in ("label only", "not found")


@pytest.mark.parametrize(
    "text",
    [
        "請求書は発送後、遅滞なく送付します。",
        "住所 非公開\n返金のご請求には遅滞なく対応します。",
        "住所・電話番号\nご請求額は遅滞なくお知らせします。",
        "遅滞なく開示します。\n" + "あ" * 300 + "\n住所\n電話番号",
    ],
    ids=["invoice", "refund-claim", "claim-amount", "statement-far-away"],
)
def test_jp_statement_must_be_near_and_about_disclosure(capsys, tmp_path, text):
    status, _ = check_text(capsys, tmp_path, "jp", text)
    assert status["address"] != "omitted with statement"
    assert status["phone"] != "omitted with statement"


def test_jp_statement_near_the_item_is_reported_with_medium_confidence(capsys, tmp_path):
    text = "住所・電話番号\nご請求があった場合には、遅滞なく開示いたします。"
    status, items = check_text(capsys, tmp_path, "jp", text)
    assert status["address"] == status["phone"] == "omitted with statement"
    assert items["address"]["confidence"] == "medium"
    assert items["address"]["status_text"] == "a disclosure-on-request statement was found near this item"


def test_de_address_without_heading_is_found_medium(capsys, tmp_path):
    status, items = check_text(capsys, tmp_path, "de", "Beispiel GmbH\nMusterstraße 1, 10115 Berlin")
    assert status["name_address"] == "found"
    assert items["name_address"]["confidence"] == "medium"


def test_de_address_needs_street_and_postcode(capsys, tmp_path):
    status, _ = check_text(capsys, tmp_path, "de", "Anschrift: 10115 Berlin")
    assert status["name_address"] == "label only"
    status, items = check_text(capsys, tmp_path, "de", "Anschrift: Musterstraße 1\n10115 Berlin")
    assert status["name_address"] == "found"
    assert items["name_address"]["confidence"] == "high"


# Wording seen on real UK shops (2026-12-07) that the rules missed.
@pytest.mark.parametrize(
    ("item_id", "text", "expected"),
    [
        ("email", "T: 01234 567890\nE: sales@shop.example", "found"),
        ("price_basis", "Mugs from £8.00 EXCL. VAT", "mentioned"),
        ("price_basis", "Taxes calculated at checkout.", "mentioned"),
        ("price_basis", "Tax included. Shipping calculated at checkout.", "mentioned"),
        ("address", "Hebridean Tea\nColl View, Caolis, Isle of Tiree, PA77 6TS", "found"),
    ],
    ids=["email-e-colon", "excl-vat", "taxes-at-checkout", "tax-included", "address-no-heading"],
)
def test_uk_wording_from_real_shops(capsys, tmp_path, item_id, text, expected):
    status, _ = check_text(capsys, tmp_path, "uk", text)
    assert status[item_id] == expected


def test_uk_address_without_heading_is_medium_and_needs_a_comma(capsys, tmp_path):
    _, items = check_text(capsys, tmp_path, "uk", "Coll View, Caolis, Isle of Tiree, PA77 6TS")
    assert items["address"]["confidence"] == "medium"
    for text in ["Order AB1 2CD was sent", "Sizes M L XL2 3XL", "Code: PA77 6TS"]:
        status, _ = check_text(capsys, tmp_path, "uk", text)
        assert status["address"] == "not found", text
    status, _ = check_text(capsys, tmp_path, "uk", "Address:\nUnit 5 Leeds LS1 4AP")
    assert status["address"] == "found"  # with a heading, no comma is needed (as before)


@pytest.mark.parametrize("text", ["E: see the form below", "TYPE: loose leaf, 50g", "Size E: 12"])
def test_uk_e_colon_without_an_email_is_not_found(capsys, tmp_path, text):
    status, _ = check_text(capsys, tmp_path, "uk", text)
    assert status["email"] in ("label only", "not found")


# Words that mean something else, seen on real shops (2026-12-07, second run). The texts are made up.
OTHER_MEANING = [
    # Abwicklung = handling an order, not a company being wound up.
    ("de", "liquidation", "Wir nutzen Ihre Daten ausschließlich zur Abwicklung Ihrer Online-Bestellung."),
    ("de", "liquidation", "Zur Abwicklung von Zahlungen kann sich der Anbieter weiterer Zahlungsdienste bedienen."),
    # The data protection authority is not the authority that licenses the business.
    ("de", "supervisory_authority", "Du hast das Recht, dich bei einer Datenschutz-Aufsichtsbehörde zu beschweren:"),
    ("de", "supervisory_authority",
     "Im Falle von Verstößen gegen die DSGVO steht Ihnen ein Beschwerderecht bei einer Aufsichtsbehörde zu."),
    # A complaint to the data protection regulator is not the shop's complaint handling.
    ("uk", "complaints", "Lodge a complaint with the ICO (Information Commissioner's Office)"),
    # Closing a customer's account is not a subscription term.
    ("uk", "subscription_terms",
     "We may take measures to suspend or terminate your account if we suspect any misuse or unauthorised access."),
    # Ending a subscription is not the right to cancel a distance contract.
    ("uk", "cancellation", "Yes. You can cancel your subscription. If you'd rather have a break, email us."),
    # A number or a "label:" right before the comma: not a place name before a postcode.
    ("uk", "address", "Total 5, AB1 2CD"),
    ("uk", "address", "Qty 5, SW1A 1AA ref"),
    ("uk", "address", "Colour: red, B1 2CD"),
    # The keyword is inside a sentence that goes on; the address on the next line belongs to something else.
    ("uk", "email", "Offers and news by email. Unsubscribe any time. Privacy\nnews@shop.example"),
]


@pytest.mark.parametrize("case", OTHER_MEANING, ids=[f"{c}-{i}-{n}" for n, (c, i, _) in enumerate(OTHER_MEANING)])
def test_words_with_another_meaning_are_not_the_item(capsys, tmp_path, case):
    code, item_id, text = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] not in ("found", "mentioned")


# The same items in the sense the rule means: still read.
SAME_ITEM_STILL_READ = [
    ("de", "liquidation", "mentioned", "Beispiel GmbH i.L.\nAm Markt 3\n80331 München"),
    ("de", "liquidation", "mentioned", "Beispiel GmbH in Liquidation"),
    ("de", "liquidation", "mentioned", "Die Gesellschaft ist in Abwicklung befindlich."),
    ("de", "supervisory_authority", "mentioned", "Zuständige Aufsichtsbehörde: Landratsamt Musterkreis"),
    ("uk", "complaints", "mentioned", "If you have any complaints about your order, follow our complaints procedure."),
    ("uk", "subscription_terms", "mentioned", "Your subscription renews every month until you end it."),
    ("uk", "cancellation", "mentioned", "You can cancel your order within 14 days of delivery."),
    ("uk", "address", "found", "Coll View, Caolis, Isle of Tiree, PA77 6TS"),
    ("uk", "address", "found", "Unit 4, 12 High Street, LS1 4AP"),
    ("uk", "email", "found", "We're Example Trading Ltd. You can contact us at:\nhelp@shop.example"),
    ("uk", "price_basis", "mentioned", "Shipping, taxes, and discounts calculated at checkout."),
    ("uk", "price_basis", "mentioned", "Shipping, taxes, and discount codes calculated at checkout."),
]


@pytest.mark.parametrize("case", SAME_ITEM_STILL_READ,
                         ids=[f"{c}-{i}-{n}" for n, (c, i, _, _) in enumerate(SAME_ITEM_STILL_READ)])
def test_the_item_in_its_own_sense_is_still_read(capsys, tmp_path, case):
    code, item_id, expected, text = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == expected


@pytest.mark.parametrize(
    ("code", "item_id", "text"),
    [
        ("eu", "withdrawal", "We deliver in 14 days or less. Withdrawal symbols 14 days ago."),
        ("eu", "withdrawal", "Withdrawal of the old model 14 days ago"),
        ("eu", "withdrawal", "We changed the right of withdrawal 3 days ago."),
        ("uk", "cancellation_period", "Cancellation of the event happened 14 days ago."),
        ("uk", "cancellation", "Returns of the old range closed 14 days ago."),
        ("de", "name_address", "Anbieter von 12345 Produkten"),
        ("br", "withdrawal", "Devolução do modelo antigo há 14 dias."),
        ("in", "returns_refund", "Return of the founder 14 days ago."),
    ],
    ids=["eu-symbols", "eu-old-model", "eu-past", "uk-event", "uk-returns", "de-anbieter", "br-past", "in-past"],
)
def test_withdrawal_like_items_are_never_found_high(capsys, tmp_path, code, item_id, text):
    _, items = check_text(capsys, tmp_path, code, text)
    assert items[item_id]["status"] in ("not found", "label only")


@pytest.mark.parametrize(
    ("code", "item_id", "text"),
    [
        ("eu", "withdrawal", "You have the right of withdrawal within 14 days."),
        ("uk", "cancellation_period", "You have the right to cancel within 14 days of delivery."),
        ("eu", "withdrawal", "Sie haben ein Widerrufsrecht von 14 Tagen."),
        ("br", "withdrawal", "Você tem direito de arrependimento em 7 dias."),
    ],
    ids=["eu", "uk", "eu-german", "br"],
)
def test_withdrawal_phrase_is_mentioned_medium_with_period(capsys, tmp_path, code, item_id, text):
    _, items = check_text(capsys, tmp_path, code, text)
    assert items[item_id]["status"] == "mentioned"
    assert items[item_id]["confidence"] == "medium"
    assert "period:" in items[item_id]["evidence"]


PLAIN_WORDING = [
    ("uk", "cancellation", "You can cancel within 14 days of delivery."),
    ("uk", "cancellation", "You may cancel your order within 14 days of receiving it."),
    ("uk", "cancellation_period", "You can cancel within 14 days of delivery."),
    ("jp", "returns", "商品到着後8日以内であれば返品を承ります。"),
    ("jp", "returns", "お客様都合による返品はお受けできません。"),
    ("eu", "withdrawal", "Sie können diesen Vertrag innerhalb von 14 Tagen ohne Angabe von Gründen widerrufen."),
    ("eu", "withdrawal", "Du kannst innerhalb von 14 Tagen widerrufen."),
    ("eu", "withdrawal",
     "Sie haben das Recht, binnen vierzehn Tagen ohne Angabe von Gründen diesen Vertrag zu widerrufen."),
    ("eu", "withdrawal", "Vous pouvez vous rétracter dans un délai de 14 jours."),
    ("eu", "withdrawal", "Puede ejercer su desistimiento en 14 días."),
    ("eu", "withdrawal", "Il diritto di recesso dura 14 giorni."),
    ("eu", "withdrawal", "U kunt de overeenkomst binnen 14 dagen herroepen."),
    ("in", "returns_refund", "You can return the product within 7 days of delivery."),
    ("br", "withdrawal", "Você pode desistir da compra em até 7 dias."),
    ("br", "withdrawal", "Aceitamos devoluções em até 7 dias corridos"),
    ("kr", "withdrawal_refund", "수령일로부터 7일 이내에 환불 가능합니다."),
]


@pytest.mark.parametrize(("code", "item_id", "text"), PLAIN_WORDING,
                         ids=[f"{c}-{i}-{n}" for n, (c, i, _) in enumerate(PLAIN_WORDING)])
def test_plain_withdrawal_wording_is_mentioned(capsys, tmp_path, code, item_id, text):
    _, items = check_text(capsys, tmp_path, code, text)
    assert items[item_id]["status"] == "mentioned"
    assert items[item_id]["confidence"] == "medium"


# Unrelated everyday sentences that contain a withdrawal / return / cancel word. None may be "mentioned".
UNRELATED = [
    ("uk", "cancellation", "Cookie settings: you can withdraw consent at any time."),
    ("eu", "withdrawal", "Cookie settings: you can withdraw consent at any time."),
    ("uk", "cancellation", "You can withdraw cash at the counter."),
    ("uk", "cancellation", "Click here to return to the shop."),
    ("uk", "cancellation", "In return for your review you get a coupon within 3 days."),
    ("uk", "cancellation", "Your tax refund from the government arrives within 30 days."),
    ("uk", "cancellation", "We help clients claim a VAT refund within 90 days."),
    ("uk", "cancellation", "Press Esc to cancel."),
    ("uk", "cancellation", "The concert may cancel if it rains."),
    ("uk", "cancellation", "If you change your mind about the colour, use the filter."),
    ("uk", "cancellation", "Change your mind, change your life."),
    ("uk", "cancellation", "The hotel city tax is non-refundable."),
    ("uk", "cancellation", "Non-refundable deposits are common in rentals."),
    ("in", "returns_refund", "Return to the home page."),
    ("in", "returns_refund", "Tax return filing opens within 10 days."),
    ("in", "returns_refund", "Income tax refund status."),
    ("eu", "withdrawal", "Sie können Ihre Einwilligung jederzeit widerrufen."),
    ("eu", "withdrawal", "Der Widerruf der Pressemitteilung kam überraschend."),
    ("eu", "withdrawal", "Die Rückgabe der Leihbücher erfolgt in der Bibliothek."),
    ("eu", "withdrawal", "Rückgabe des Schlüssels beim Hausmeister."),
    ("eu", "withdrawal", "Die Rücksendung des Formulars an das Amt."),
    ("eu", "withdrawal", "Rücksendungen an den Absender sind selten."),
    ("eu", "withdrawal", "Retour à la page d'accueil."),
    ("eu", "withdrawal", "Le retour du printemps dans 10 jours."),
    ("eu", "withdrawal", "Vous pouvez retirer votre consentement à tout moment."),
    ("eu", "withdrawal", "Le témoin a voulu se rétracter."),
    ("eu", "withdrawal", "La devolución de impuestos llega pronto."),
    ("eu", "withdrawal", "Devolución del libro a la biblioteca."),
    ("eu", "withdrawal", "El desistimiento de la demanda fue aceptado."),
    ("eu", "withdrawal", "Il recesso estivo del parlamento."),
    ("eu", "withdrawal", "Durante il recesso gli studenti giocano."),
    ("eu", "withdrawal", "De minister wil het besluit herroepen."),
    ("eu", "withdrawal", "Het herroepen van een getuigenis is zeldzaam."),
    ("br", "withdrawal", "A devolução do imposto de renda sai em maio."),
    ("br", "withdrawal", "Devolução do livro na biblioteca."),
    ("br", "withdrawal", "Não vamos desistir do projeto."),
    ("br", "withdrawal", "Desistir nunca é fácil."),
    ("br", "withdrawal", "Ele sentiu arrependimento."),
    ("br", "withdrawal", "Você pode revogar o consentimento a qualquer momento."),
    ("kr", "withdrawal_refund", "교환학생 프로그램 안내."),
    ("kr", "withdrawal_refund", "명함 교환은 행사장에서."),
    ("kr", "withdrawal_refund", "환불금융"),
    ("kr", "withdrawal_refund", "세금 환불 신청 방법."),
    ("kr", "withdrawal_refund", "반품 물류 센터 채용 공고."),
    ("kr", "withdrawal_refund", "반품률 통계 발표."),
    ("kr", "withdrawal_refund", "개인정보 수집 동의 철회 방법."),
    ("jp", "returns", "返品物流の効率化セミナーを開催します。"),
    ("jp", "returns", "返品率の統計を発表しました。"),
    ("jp", "returns", "キャンセル待ちが可能です。"),
    ("jp", "returns", "キャンセル界隈の話題です。"),
    ("jp", "returns", "返金詐欺に注意してください。"),
    ("jp", "returns", "同意を撤回することができます。"),
]


@pytest.mark.parametrize(("code", "item_id", "text"), UNRELATED,
                         ids=[f"{c}-{n}" for n, (c, _, _) in enumerate(UNRELATED)])
def test_unrelated_sentence_is_not_mentioned(capsys, tmp_path, code, item_id, text):
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == "not found"


@pytest.mark.parametrize(
    ("code", "item_id", "text"),
    [
        ("kr", "withdrawal_refund", "교환 및 반품 안내"),
        ("uk", "cancellation", "You can withdraw from the contract within 14 days."),
        ("uk", "cancellation", "Send it back within 30 days for a full refund."),
        ("uk", "cancellation", "Changed your mind? You can return items within 30 days."),
        ("uk", "cancellation", "If you change your mind, send it back within 14 days."),
        ("eu", "withdrawal", "If you change your mind, you may send it back within 14 days."),
        ("eu", "withdrawal", "Rücksendungen sind innerhalb von 30 Tagen kostenlos."),
        ("eu", "withdrawal", "Sie haben ein Rückgaberecht von 30 Tagen."),
        ("eu", "withdrawal", "Sie können den Vertrag widerrufen."),
    ],
    ids=["kr-heading", "uk-withdraw-contract", "uk-send-back", "uk-changed-mind", "uk-change-mind",
         "eu-change-mind", "eu-ruecksendung", "eu-rueckgaberecht", "eu-vertrag"],
)
def test_more_plain_wording_is_mentioned(capsys, tmp_path, code, item_id, text):
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == "mentioned"


@pytest.mark.parametrize(
    ("case", "text"),
    [
        (("jp", "price", "found"), "販売価格 送料込み 1,980円"),
        (("jp", "price", "found"), "販売価格 1,980円（税込・送料無料）"),
        (("uk", "total_price", "found"), "Price incl. shipping £10"),
        (("eu", "total_price", "found"), "Preis inkl. Versand: 19,90 €"),
        (("in", "total_price", "label only"), "Price: ask us. Shipping: Rs 40"),
        (("in", "total_price", "label only"), "Price: ask us.\nDelivery fee: Rs 40"),
        (("eu", "total_price", "label only"), "Price: on request. Shipping: 4,90 €"),
    ],
    ids=["jp-shipping-included", "jp-tax-included", "uk-incl-shipping", "eu-inkl-versand",
         "in-shipping-line", "in-delivery-fee-line", "eu-shipping-line"],
)
def test_price_with_shipping_wording(capsys, tmp_path, case, text):
    code, item_id, expected = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == expected


# Withdrawal sentences with the number of days before or after the verb.
NUMBER_ORDER = [
    ("eu", "Vous disposez de 14 jours pour vous rétracter."),
    ("eu", "Dispone de 14 días para desistir del contrato."),
    ("eu", "Tienes 14 días para devolver el producto."),
    ("eu", "Hai diritto di recedere entro 14 giorni dal ricevimento."),
    ("eu", "Vous avez 30 jours pour retourner votre article."),
    ("eu", "Vous pouvez renvoyer le produit dans un délai de 14 jours."),
    ("eu", "Puede devolver su pedido en un plazo de 30 días."),
    ("eu", "Hai 14 giorni per restituire il prodotto."),
    ("eu", "Puoi restituire gli articoli entro 30 giorni."),
    ("eu", "Je hebt 14 dagen om het product te retourneren."),
    ("eu", "U kunt de bestelling binnen 14 dagen herroepen."),
    ("eu", "Sie haben 14 Tage Zeit, um den Vertrag zu widerrufen."),
    ("eu", "Sie können die Ware innerhalb von 30 Tagen zurücksenden."),
    ("eu", "You have 14 days to return the item."),
    ("eu", "You have 30 days to cancel your order."),
    ("eu", "Você tem 7 dias para desistir da compra."),
    ("eu", "Pode devolver o produto em até 7 dias."),
    ("br", "Você tem 7 dias para desistir da compra."),
    ("br", "Prazo de 7 dias para devolução do produto."),
    ("br", "Você pode devolver o produto em até 7 dias."),
]


@pytest.mark.parametrize(("code", "text"), NUMBER_ORDER,
                         ids=[f"{c}-{n}" for n, (c, _) in enumerate(NUMBER_ORDER)])
def test_withdrawal_with_days_in_either_order_is_mentioned(capsys, tmp_path, code, text):
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status["withdrawal"] == "mentioned"


@pytest.mark.parametrize("code", ["eu", "br"])
def test_giving_up_smoking_is_not_withdrawal(capsys, tmp_path, code):
    status, _ = check_text(capsys, tmp_path, code, "Veja como desistir de fumar em 7 dias.")
    assert status["withdrawal"] == "not found"


DE_ONLY_NOTE = ("Germany's rule set here covers the Impressum only. "
                "For withdrawal and pre-contract information, add eu: --country de,eu")


@pytest.mark.parametrize(
    ("args", "shown"),
    [(["--country", "de"], True), ([], True), (["--country", "de,eu"], False), (["--country", "jp"], False)],
    ids=["given", "guessed", "with-eu", "other"],
)
def test_de_only_note(capsys, args, shown):
    assert main(["check", str(ROOT / "examples/de-incomplete.html"), *args]) == 0
    out = capsys.readouterr().out
    assert (DE_ONLY_NOTE in out) is shown
    if "de,eu" not in args:  # one country: the default output stays within 40 lines
        assert len(out.splitlines()) <= 40


@pytest.mark.parametrize("text", [
    "You have 14 days to cancel your order.",
    "You have 14 days from receiving your goods to cancel.",
    "You have 14 days to return your item.",
])
def test_uk_days_before_the_verb(capsys, tmp_path, text):
    status, _ = check_text(capsys, tmp_path, "uk", text)
    assert status["cancellation"] == "mentioned"
    assert status["cancellation_period"] == "mentioned"


# One sentence each: days before the verb, days after the verb, a noun phrase, a "no returns" statement.
LANGUAGE_SENTENCES = {
    "en": ["You have 14 days to cancel your order.", "You can return items within 30 days.",
           "Our returns policy is simple.", "No returns accepted."],
    "de": ["Sie haben 14 Tage Zeit, um den Vertrag zu widerrufen.",
           "Sie können die Ware innerhalb von 30 Tagen zurücksenden.",
           "Sie haben ein Rückgaberecht.", "Die Rückgabe ist ausgeschlossen."],
    "fr": ["Vous disposez de 14 jours pour vous rétracter.", "Retournez votre commande sous 14 jours.",
           "Retours gratuits.", "Aucun retour n'est accepté."],
    "es": ["Dispone de 14 días para desistir del contrato.", "Puede devolver su pedido en un plazo de 30 días.",
           "Política de devoluciones.", "No se aceptan devoluciones."],
    "it": ["Hai 14 giorni per restituire il prodotto.", "Hai diritto di recedere entro 14 giorni dal ricevimento.",
           "Politica di reso.", "Non si accettano resi."],
    "nl": ["Je hebt 14 dagen om het product te retourneren.", "Je kunt retourneren binnen 30 dagen.",
           "Je kunt je bestelling binnen 14 dagen annuleren.", "Ons retourbeleid.",
           "Retourneren is niet mogelijk."],
    "pt": ["Você tem 7 dias para desistir da compra.", "Pode devolver o produto em até 7 dias.",
           "Política de trocas e devoluções.", "Não aceitamos devoluções."],
    "ja": ["商品到着後8日以内であれば返品できます。", "返品は到着後8日以内にご連絡ください。",
           "返品特約", "返品不可"],
    "ko": ["수령일로부터 7일 이내에 환불 가능합니다.", "반품은 수령 후 7일 이내에 신청하세요.",
           "환불 정책", "반품 불가"],
}
# Country -> (withdrawal-type item, languages its pages are checked in).
COUNTRY_LANGUAGES = {
    "eu": ("withdrawal", ["en", "de", "fr", "es", "it", "nl", "pt"]),
    "uk": ("cancellation", ["en"]),
    "in": ("returns_refund", ["en"]),
    "jp": ("returns", ["ja", "en"]),
    "kr": ("withdrawal_refund", ["ko", "en"]),
    "br": ("withdrawal", ["pt", "en"]),
}
COUNTRY_LANGUAGE_CASES = [
    (code, item_id, lang, text)
    for code, (item_id, langs) in COUNTRY_LANGUAGES.items()
    for lang in langs
    for text in LANGUAGE_SENTENCES[lang]
]


@pytest.mark.parametrize(
    ("case", "text"),
    [((code, item_id), text) for code, item_id, _, text in COUNTRY_LANGUAGE_CASES],
    ids=[f"{code}-{lang}-{n}" for n, (code, _, lang, _) in enumerate(COUNTRY_LANGUAGE_CASES)],
)
def test_every_country_reads_each_of_its_languages(capsys, tmp_path, case, text):
    code, item_id = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == "mentioned"


# us-ca online cancellation is about subscriptions and auto-renewal, not returns or order cancellation.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Returns accepted within 30 days.", "not found"),
        ("You have 14 days to cancel your order.", "not found"),
        ("Free returns within 30 days. Return to home. Cancel", "not found"),
        ("You can cancel your subscription anytime from your account page.", "mentioned"),
        ("To turn off auto-renewal, go to Settings.", "mentioned"),
        ("How to cancel: Account > Manage subscription.", "mentioned"),
    ],
)
def test_us_ca_online_cancellation_is_about_subscriptions(capsys, tmp_path, text, expected):
    status, _ = check_text(capsys, tmp_path, "us-ca", text)
    assert status["online_cancellation"] == expected


def test_notes_and_disclaimer_headers(capsys):
    assert main(["check", str(ROOT / "examples/de-incomplete.html"), "--country", "de"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert f"Note: {DE_ONLY_NOTE}" in lines
    assert not any(line.startswith("Input note") for line in lines)
    assert sum(line.startswith("Important: ") for line in lines) == 1


def test_uk_period_needs_14_days_in_the_same_sentence(capsys, tmp_path):
    status, _ = check_text(capsys, tmp_path, "uk", "You can cancel your order at any time before dispatch.")
    assert status["cancellation"] == "mentioned"
    assert status["cancellation_period"] == "not found"


def test_past_return_sentence_is_not_counted(capsys, tmp_path):
    status, _ = check_text(capsys, tmp_path, "jp", "14日前に返品を承りました。")
    assert status["returns"] == "not found"


@pytest.mark.parametrize(
    ("code", "item_id", "text"),
    [
        ("jp", "price", "送料 500円"),
        ("jp", "price", "配送料金 800円"),
        ("uk", "total_price", "Postage 3 GBP"),
        ("eu", "total_price", "Versandkosten: 4,90 €"),
        ("in", "total_price", "Shipping price: Rs. 49"),
    ],
    ids=["jp-shipping", "jp-delivery-fee", "uk-postage", "eu-versand", "in-shipping"],
)
def test_shipping_line_is_not_the_price(capsys, tmp_path, code, item_id, text):
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] in ("not found", "label only")


def test_price_line_with_shipping_note_is_still_the_price(capsys, tmp_path):
    status, _ = check_text(capsys, tmp_path, "jp", "販売価格 1,000円（送料別 500円）")
    assert status["price"] == "found"


def test_summary_line_says_counts_not_a_statement(capsys):
    assert main(["check", str(ROOT / "examples/de-incomplete.html"), "--country", "de"]) == 0
    summary = [line for line in capsys.readouterr().out.splitlines() if line.startswith("Summary:")][0]
    assert summary.endswith(" (counts of text matches, not a statement about the law)")


def all_keywords_text(rule):
    return "\n".join(k for item in rule["items"] for k in item["detect"]["keywords"])


@pytest.mark.parametrize("code", ORDER)
def test_high_only_when_a_value_shape_matched(capsys, tmp_path, code):
    from sellernotice.rules import load_rule

    rule = load_rule(code)
    for item in rule["items"]:
        if "pattern" not in item["detect"]:
            assert item["confidence"] != "high", f"{code}/{item['id']}"
    path = tmp_path / "all.html"
    links = "".join(f"<a href='/x'>{k}</a>" for item in rule["items"] for k in item["detect"]["keywords"])
    path.write_text(f"<html><body><p>{all_keywords_text(rule)}</p>{links}</body></html>", encoding="utf-8")
    report, _ = run_json(capsys, str(path), "--country", code)
    patterns = {item["id"] for item in rule["items"] if "pattern" in item["detect"]}
    for item in report["countries"][0]["items"]:
        if item["confidence"] == "high" and item["status"] != "not found":
            assert item["id"] in patterns and item["status"] == "found", f"{code}/{item['id']}"


def test_jp_refund_sentence_is_not_a_disclosure_statement(capsys, tmp_path):
    status, _ = check_text(capsys, tmp_path, "jp", "住所 非公開\n返金のご請求には遅滞なく対応しお知らせします")
    assert status["address"] != "omitted with statement"


@pytest.mark.parametrize(
    ("code", "status"),
    [("jp", "checked against the primary text")]
    + [(c, SUMMARY_STATUS) for c in ("de", "br", "eu", "uk")]
    + [(c, "draft: from reprints or secondary sources") for c in ("kr", "in", "us-ca")],
)
def test_rule_status_wording(code, status):
    from sellernotice.rules import load_rule

    assert load_rule(code)["status"] == status


def test_version():
    from sellernotice import __version__

    assert __version__ == "0.3.1"


def test_en_us_alone_does_not_pick_us_ca(capsys, tmp_path):
    path = tmp_path / "us.html"
    path.write_text("<html lang='en-US'><body><p>Price $10. Privacy Policy</p></body></html>", encoding="utf-8")
    assert main(["check", str(path)]) == 2
    err = capsys.readouterr().err
    assert "us-ca" in err


def test_legend_explains_columns_and_next_step(capsys):
    assert main(["check", str(ROOT / "examples/jp-individual.html"), "--country", "jp"]) == 0
    out = capsys.readouterr().out
    assert "CONF = how sure the text match is (high: matched by shape; low: guessed from headings)" in out
    assert "SOURCE = how the rule text was checked" in out
    assert "(if it applies) = only some sellers need this item; see --full" in out
    assert "For items marked not found or label only, check that your page states them in plain text." in out
    assert "could not tell" not in out


def test_full_output_shows_basis_and_source(capsys):
    assert main(["check", str(ROOT / "examples/jp-individual.html"), "--country", "jp", "--full"]) == 0
    out = capsys.readouterr().out
    assert "basis: Act Art. 11 item 1" in out
    assert "source: https://laws.e-gov.go.jp/" in out
    assert "applies:" in out


@pytest.mark.parametrize("code, first_source", [
    ("jp", "https://laws.e-gov.go.jp/document?lawid=351AC0000000057"),
    ("de", "https://www.gesetze-im-internet.de/ddg/__5.html"),
    ("br", "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2013/decreto/d7962.htm"),
])
def test_default_output_names_rule_date_and_sources(capsys, code, first_source):
    assert main(["check", str(ROOT / "examples/de-incomplete.html"), "--country", code]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("Rule status: ") and line.endswith(", as of 2026-12-05") for line in lines)
    sources = [line for line in lines if line.startswith("Sources: ")]
    assert len(sources) == 1
    assert sources[0].split()[1] == first_source


def test_json_lists_sources_once_each(capsys):
    report, _ = run_json(capsys, str(ROOT / "examples/de-incomplete.html"), "--country", "eu")
    sources = report["countries"][0]["sources"]
    assert sources == list(dict.fromkeys(sources))
    assert "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32000L0031" in sources


# Missed items seen on real shop pages (2026-12-06). Each text keeps only the shape that was missed;
# names and numbers are made up.
MISSED_SHAPES = [
    # Postcode after 〒 without a hyphen.
    ("jp", "address", "found", "事業者の所在地\n〒1000001\n東京都千代田区架空1-2-3"),
    # Phone under the label 連絡先 (contact).
    ("jp", "phone", "found", "事業者の所在地\n〒100-0001 東京都千代田区架空1-2-3\n事業者の連絡先\n090-0000-0000"),
    # German wording of the model form and of the return costs.
    ("eu", "withdrawal_form", "mentioned", "Sie können dafür das beigefügte Muster-Widerrufsformular verwenden."),
    ("eu", "return_costs", "mentioned", "Sie tragen die unmittelbaren Kosten der Rücksendung der Waren."),
    # German Impressum lead line before the trader name.
    ("eu", "trader_name", "mentioned", "Angaben gemäß § 5 DDG:\nErika Beispiel\nAm Beispielhang 12\n12345 Musterort"),
    # UK footer: short register and VAT labels, VAT number without GB.
    ("uk", "register", "found", "Example Trading Ltd\nCo Reg: 01234567 | VAT: 123 4567 89"),
    ("uk", "register", "found", "Company No. 01234567"),
    ("uk", "vat_number", "found", "Example Trading Ltd\nCo Reg: 01234567 | VAT: 123 4567 89\n020 7946 0000"),
]


@pytest.mark.parametrize("case", MISSED_SHAPES, ids=[f"{c}-{i}-{n}" for n, (c, i, _, _) in enumerate(MISSED_SHAPES)])
def test_missed_shapes_are_read(capsys, tmp_path, case):
    code, item_id, expected, text = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == expected


# One near miss for each shape above: these must not reach the status in the third column or above.
NEAR_MISSES = [
    ("jp", "address", "label only", "事業者の所在地\n受付番号 1234567 でお問い合わせください"),
    ("jp", "phone", "not found", "事業者の連絡先\nお問い合わせフォームからご連絡ください"),
    ("jp", "seller_name", "not found", "特定商取引法に基づく表記\nHOME\nBLOG\nCATEGORY\nNEW\nトップス"),
    ("de", "name_address", "not found", "Seite 2\n12345 Ergebnisse"),
    ("de", "name_address", "not found", "Bestellung vom 12\n10000 Kunden"),
    ("eu", "address", "not found", "Bestellung vom 12\n10000 Kunden"),
    ("eu", "phone", "not found", "<html><body><p>Kontakt</p><p><a href='mailto:info@example.com'>Mail</a>"
                                 "<a href='tel:support'>Anrufen</a></p></body></html>"),
    ("eu", "withdrawal_form", "not found", "Nutzen Sie unser Kontaktformular für Fragen zum Widerrufsrecht."),
    ("eu", "return_costs", "not found", "Rücksendung oder Stornierung"),
    ("eu", "trader_name", "not found",
     "Für die Inhalte der verlinkten Seiten ist stets der jeweilige Anbieter oder Betreiber "
     "der Seiten verantwortlich."),
    ("uk", "register", "not found", "VAT Reg No: GB 123 4567 89"),
    ("uk", "vat_number", "label only", "VAT: call us on 020 7946 0000"),
    ("uk", "address", "not found", "Use code SAVE10 at checkout. Sizes S to 3XL."),
    # Brazil: delivery tracking, a refund sentence and product stock are not payment or delivery terms.
    ("br", "payment_delivery", "not found",
     "Acompanhe a entrega do pedido\n"
     "Após a confirmação, nossa equipe fornecerá orientações para regularização da entrega.\n"
     "O prazo para disponibilização do valor pode variar de acordo com o meio de pagamento utilizado.\n"
     "A troca estará sujeita à disponibilidade do produto desejado."),
]


@pytest.mark.parametrize("case", NEAR_MISSES, ids=[f"{c}-{i}-{n}" for n, (c, i, _, _) in enumerate(NEAR_MISSES)])
def test_near_misses_are_not_read_as_the_item(capsys, tmp_path, case):
    code, item_id, expected, text = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] == expected


@pytest.mark.parametrize("text", ["Formas de pagamento\nPix, boleto e cartão de crédito.",
                                  "Prazo de entrega: até 10 dias úteis."])
def test_br_payment_and_delivery_terms_are_still_mentioned(capsys, tmp_path, text):
    status, _ = check_text(capsys, tmp_path, "br", text)
    assert status["payment_delivery"] == "mentioned"


# Shapes with no label that are not the seller's details: an example, a customer, an article, a partner.
# None of them may count as written ("found" or "mentioned").
NOT_THE_SELLER = [
    ("uk", "address", "Free delivery across the UK. Example: send the parcel to SW1A 1AA for testing."),
    ("uk", "address", "Customer story: Jane from M1 1AE said the candles arrived in two days.\n"
                      "Stores: Leeds LS1 4AP, Bristol BS1 5TR."),
    ("uk", "address", "Contact\nExample: send the parcel to SW1A 1AA for testing."),
    ("jp", "seller_name", "特商法表記の書き方\n初心者向けガイド\nこんにちは\n電話番号\n住所\nメールアドレス"),
    ("jp", "seller_name",
     "特定商取引法に基づく表記について解説します\n特商法とは何か\n田中さんの記事\n住所\n電話番号\n販売価格"),
    ("jp", "seller_name", "特定商取引法に基づく表記\nお問い合わせ\nトップへ戻る\nメールアドレス\n電話番号\n住所"),
    ("jp", "seller_name", "特定商取引法に基づく表記\nみほんや\n事業者の所在地\n東京都千代田区架空1-2-3"),
    ("jp", "phone", "<html><body><p>Our partner shop: <a href='tel:0301234567'>their desk</a></p></body></html>"),
    ("jp", "phone", "<html><body><p>お問い合わせ</p><p>提携店: <a href='tel:0301234567'>窓口</a></p></body></html>"),
    ("eu", "phone", "<html><body><p>Kontakt</p><p>Partner: <a href='tel:0301234567'>Werkstatt</a></p></body></html>"),
    ("de", "name_address", "Unser Spaziergang endete\nAm Waldrand 12\n12345 Musterstadt\nbei Kaffee und Kuchen."),
    ("eu", "address", "Unser Spaziergang endete\nAm Waldrand 12\n12345 Musterstadt\nbei Kaffee und Kuchen."),
    ("de", "name_address", "Das sagt unsere Kundin:\nIm Tal 5\n10115 Berlin\nSuper Seife!"),
    ("eu", "address", "Das sagt unsere Kundin:\nIm Tal 5\n10115 Berlin\nSuper Seife!"),
    ("de", "name_address", "Lieferbeispiel: Schicken Sie das Paket an\nAm Markt 3\n80331 München"),
    ("eu", "address", "Lieferbeispiel: Schicken Sie das Paket an\nAm Markt 3\n80331 München"),
    ("de", "name_address", "Kontakt\nLieferbeispiel: Schicken Sie das Paket an\nAm Markt 3\n80331 München"),
    ("de", "name_address", "Wenn Sie Ihr Widerrufsrecht auszuüben wollen, schreiben Sie an unseren "
                           "Logistikpartner:\nAuf der Heide 7\n28195 Bremen"),
    ("eu", "address", "Wenn Sie Ihr Widerrufsrecht auszuüben wollen, schreiben Sie an unseren "
                      "Logistikpartner:\nAuf der Heide 7\n28195 Bremen"),
    ("uk", "address", "Our returns partner depot is at 4 Mill Lane, Leeds LS1 4AP"),
    ("uk", "address", "our supplier, Brown Ltd, 22 Station Road, Reading RG1 1AA"),
    ("uk", "address", "Where does the postcode SW1A 1AA belong? A quiz about a street whose Address is well known."),
]


@pytest.mark.parametrize("case", NOT_THE_SELLER, ids=[f"{c}-{i}-{n}" for n, (c, i, _) in enumerate(NOT_THE_SELLER)])
def test_unlabeled_shapes_are_not_read(capsys, tmp_path, case):
    code, item_id, text = case
    status, _ = check_text(capsys, tmp_path, code, text)
    assert status[item_id] not in ("found", "mentioned")
