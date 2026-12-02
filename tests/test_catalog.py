# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
import pytest

from odoo_pseudonymize.catalog import CatalogError, available_series, load_catalog


@pytest.mark.parametrize("series", ["16.0", "17.0", "18.0", "19.0"])
def test_shipped_catalogs_load(series):
    catalog = load_catalog(series)
    assert catalog.odoo_version == series
    keys = {r.key for r in catalog.rules}
    for key in ("res_partner.name", "res_partner.email", "res_users.login", "res_partner_bank.acc_number",
                "mail_message.body", "mail_mail.*", "mail_tracking_value.*"):
        assert key in keys, key
    for rule in catalog.rules:
        assert rule.model and "." in rule.model and rule.table and rule.field
    assert catalog.attachments_keep and catalog.neutralize
    # catalog variables must resolve in all SQL snippets
    for rule in catalog.rules:
        for text in (rule.opt("sql"),):
            if text:
                text.format(table=rule.table, **catalog.vars)


def test_available_series():
    assert available_series() == ["16.0", "17.0", "18.0", "19.0"]


def test_version_specific_rules():
    assert "res_partner.display_name" in {r.key for r in load_catalog("16.0").rules}
    v19 = {r.key for r in load_catalog("19.0").rules}
    assert "hr_version.wage" in v19 and "hr_contract.wage" not in v19


def _write(tmp_path, text, name="19.0.yaml"):
    (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    "text, message",
    [
        ("odoo_version: '19.0'\nrules:\n  - {model: a.b, table: a_b, field: x, rule: nope}\n", "unknown rule"),
        ("odoo_version: '19.0'\nrules:\n  - {model: a.b, table: a_b, field: x, rule: clear, sql: x}\n", "not allowed"),
        ("odoo_version: '19.0'\nrules:\n  - {model: a.b, table: a_b, rule: clear}\n", "missing 'field'"),
        ("odoo_version: '19.0'\nfoo: 1\n", "unknown keys"),
        ("odoo_version: '18.0'\n", "odoo_version must be"),
        ("odoo_version: '19.0'\nrules:\n  - {model: a.b, table: a_b, field: x, rule: clear}\n"
         "  - {model: a.b, table: a_b, field: x, rule: clear}\n", "duplicate"),
        ("odoo_version: '19.0'\nrules:\n  - {model: a.b, table: a_b, field: x, rule: fixed}\n", "exactly one"),
    ],
)
def test_invalid_catalogs(tmp_path, text, message):
    with pytest.raises(CatalogError, match=message):
        load_catalog("19.0", _write(tmp_path, text))


def test_remove_rules_must_exist(tmp_path):
    _write(tmp_path, "rules:\n  - {model: a.b, table: a_b, field: x, rule: clear}\n", "common.yaml")
    _write(tmp_path, "extends: common.yaml\nodoo_version: '19.0'\nremove_rules: [a_b.y]\n")
    with pytest.raises(CatalogError, match="remove_rules not found"):
        load_catalog("19.0", tmp_path)
