# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
import re

from odoo_pseudonymize import generators as g
from odoo_pseudonymize.keyed import KeyedHasher


def test_iban_keeps_country_and_is_valid():
    hasher = KeyedHasher()
    out = g.pseudo_iban(hasher, "DE44 5001 0517 5407 3249 31")
    assert out.startswith("DE") and len(out) == 22 and g.iban_is_valid(out)
    assert out != "DE44500105175407324931"
    assert g.pseudo_iban(hasher, "DE44500105175407324931") == out
    at = g.pseudo_iban(hasher, "AT611904300234573201")
    assert at.startswith("AT") and len(at) == 20 and g.iban_is_valid(at)


def test_plain_account_number_becomes_digits():
    out = g.pseudo_iban(KeyedHasher(), "0532013000")
    assert re.fullmatch(r"[0-9]{10}", out)


def test_email_uses_owner_name_and_safe_domain():
    hasher = KeyedHasher()
    out = g.pseudo_email(hasher, "erika@kunde-ag.de", name="Anna Becker")
    assert re.fullmatch(r"anna\.becker\.[0-9a-f]{4}@example\.invalid", out)
    assert g.pseudo_email(hasher, "erika@kunde-ag.de", name="Anna Becker") == out


def test_phone_name_street_zip_city_vat():
    hasher = KeyedHasher()
    assert re.fullmatch(r"\+49 30 [0-9]{8}", g.pseudo_phone(hasher, "+49 171 1234567"))
    assert len(g.pseudo_name(hasher, "Erika Mustermann").split()) == 2
    assert g.pseudo_company(hasher, "Kunde AG").startswith("Firma ")
    assert re.fullmatch(r".+ [0-9]+", g.pseudo_street(hasher, "Gartenweg 3"))
    zip_, city = g.pseudo_zip_city(hasher, "10117", "Berlin")
    assert zip_ and city
    assert re.fullmatch(r"DE[0-9]{9}", g.pseudo_vat(hasher, "DE 222222222"))


def test_login_pattern_and_keep_list():
    hasher = KeyedHasher()
    assert g.pseudo_login(hasher, "erika@kunde-ag.de", row_id=7) == "user7@example.invalid"
    assert g.pseudo_login(hasher, "admin", row_id=2, keep=("admin",)) == "admin"


def test_two_runs_give_different_pseudonyms():
    a, b = KeyedHasher(), KeyedHasher()
    values = ["Erika Mustermann", "Max Muster", "Anna Becker", "Hans Meier"]
    assert [g.pseudo_name(a, v) for v in values] != [g.pseudo_name(b, v) for v in values]
    assert g.pseudo_iban(a, "DE44500105175407324931") != g.pseudo_iban(b, "DE44500105175407324931")


def test_reserved_email_domains():
    for address in ("demo@example.com", "admin@yourcompany.example.com", "a@b.example", "x@shop.test",
                    "user7@example.invalid", "root@localhost"):
        assert g.is_reserved_email(address), address
    for address in ("erika@kunde-ag.de", "max@example.de", "a@notexample.com", "a@test.de"):
        assert not g.is_reserved_email(address), address
