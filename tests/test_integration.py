# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""End-to-end runs of the command line against a throw-away database."""

import base64
import json

import pytest

from odoo_pseudonymize import cli, keyed
from odoo_pseudonymize.attachments import PLACEHOLDERS
from odoo_pseudonymize.generators import iban_is_valid

# Clear values of the fixture that must not survive a run.
ORIGINALS = [
    "erika@kunde-ag.de", "kontakt@kunde-ag.de", "erika.privat@web.de", "Mustermann", "Kunde AG",
    "DE44 5001", "DE44500105175407324931", "Gartenweg", "Rosenweg", "1234567", "9998887",
    "L01X00T47", "12150685M123", "rechnung@lieferant.de", "hooks.kunde-ag.de", "erp.kunde-ag.de", "geheim",
    "max.muster@gmail.com",
]


def _filestore_args(db, tmp_path, name="dst"):
    return ("--src-filestore", str(db.src_filestore), "--dst-filestore", str(tmp_path / name))


@pytest.fixture
def done(make_db, run_cli, tmp_path):
    """One successful run with filestore; returns (db, protocol, output, dst)."""
    db = make_db()
    code, protocol, out = run_cli(db, *_filestore_args(db, tmp_path))
    assert code == cli.EXIT_OK, (out, protocol["gate"], protocol["error"])
    return db, protocol, out, tmp_path / "dst"


def test_run_ok_sets_marker(done):
    db, protocol, _out, _dst = done
    assert protocol["result"] == "ok" and protocol["exit_code"] == 0 and protocol["gate"]["passed"]
    assert protocol["odoo_version"] == "19.0"
    assert db.value("SELECT count(*) FROM ir_config_parameter WHERE key = 'zebroo.pseudonymized'") == 1


def test_partners_pseudonymised_and_consistent(done):
    db, *_ = done
    rows = dict(db.query("SELECT id, row(name, email, email_normalized, complete_name, phone)::text FROM res_partner"))
    del rows[1], rows[6]  # own company and an untouched internal user partner may keep their values
    p = {r[0]: r[1:] for r in db.query(
        "SELECT id, name, email, email_normalized, complete_name, phone, commercial_company_name FROM res_partner")}
    # own company stays
    assert p[1][0] == "Meine Firma GmbH" and p[1][1] == "info@meinefirma.de"
    name3, email3, norm3, complete3, phone3, company3 = p[3]
    assert name3 != "Erika Mustermann" and norm3.endswith("@example.invalid")
    # same e-mail -> same pseudonym in all columns and rows
    assert norm3 == p[5][1] == p[5][2]
    assert email3.endswith("@example.invalid")
    # recomputed display names follow the new names
    assert p[2][0].startswith("Firma ") and company3 == p[2][0]
    assert complete3 == "%s, %s" % (p[2][0], name3)
    assert p[4][3] == "%s, Invoice" % p[2][0]
    assert phone3.startswith("+49 30 ")
    assert "Erika" not in " ".join(rows.values())
    assert db.value("SELECT login FROM res_users WHERE id = 7") == "user7@example.invalid"
    assert db.value("SELECT login FROM res_users WHERE id = 2") == "admin"


def test_bank_and_hr(done):
    db, protocol, *_ = done
    accounts = dict(db.query("SELECT partner_id, acc_number FROM res_partner_bank"))
    assert accounts[1] == "DE89 3704 0044 0532 0130 00"
    assert accounts[3].startswith("DE") and accounts[3] != "DE44500105175407324931" and iban_is_valid(accounts[3])
    street, wage, children = db.query("SELECT private_street, wage, children FROM hr_version")[0]
    assert street != "Rosenweg 12" and float(wage) == 3000 and children == 0
    assert db.value("SELECT name FROM hr_employee") == db.value("SELECT name FROM resource_resource WHERE id = 1")
    assert db.value("SELECT name FROM resource_resource WHERE id = 2") == "Beamer"
    statuses = {(r["table"], r["field"]): r["status"] for r in protocol["rules"]}
    assert statuses[("hr_version", "wage")] == "ok"
    assert "nicht vorhanden" in statuses.values()


def test_two_runs_give_different_pseudonyms(make_db, run_cli):
    a, b = make_db(), make_db()
    assert run_cli(a, protocol_name="a.json")[0] == 0
    assert run_cli(b, protocol_name="b.json")[0] == 0
    sql = "SELECT name, email_normalized FROM res_partner WHERE id = 3"
    assert a.query(sql) != b.query(sql)


def test_mail_cleared_and_deleted(done):
    db, *_ = done
    assert db.query("SELECT DISTINCT body FROM mail_message") == [("<p>—</p>",)]
    assert db.value("SELECT count(*) FROM mail_message WHERE email_from IS NOT NULL OR subject IS NOT NULL") == 0
    assert db.value("SELECT count(*) FROM mail_mail") == 0
    assert db.value("SELECT count(*) FROM mail_tracking_value") == 0
    assert db.value("SELECT count(*) FROM mail_activity WHERE note IS NOT NULL OR summary IS NOT NULL") == 0


def test_stored_copies_and_leftovers(done):
    db, *_ = done
    leads = db.query("SELECT email_normalized, email_domain_criterion FROM crm_lead ORDER BY id")
    assert [c for _n, c in leads] == ["@example.invalid", "@example.invalid", None]
    assert db.value("SELECT count(*) FROM mail_compose_message") == 0
    phones = [p for (p,) in db.query("SELECT partner_phone FROM project_task ORDER BY id")]
    assert phones[0].startswith("+49 30 ") and phones[0] != "+49 171 1234567" and phones[1] is None
    # shipped templates stay as they are: placeholder domains are no personal data
    assert "mark.brown23@example.com" in db.value("SELECT body_html::text FROM mail_template")
    assert db.value("SELECT email FROM res_partner WHERE id = 8").endswith("@example.invalid")


def test_attachments(done):
    db, protocol, _out, dst = done
    rows = {r[0]: r[1:] for r in db.query(
        "SELECT id, name, mimetype, checksum, store_fname, db_datas IS NOT NULL, index_content FROM ir_attachment")}
    names = {r[0] for r in rows.values()}
    assert "erika.png" not in names  # deleted by catalog
    assert {"logo.png", "stuhl.png", "web.assets_backend.min.js"} <= names
    placeholder = {mime: c for mime, _e, c, _x in PLACEHOLDERS.values()}
    by_old = {4: "application/pdf", 5: "image/png", 6: "text/plain"}  # rechnung, scan, notiz
    import hashlib

    for att_id, mime in by_old.items():
        name, mimetype, checksum, store_fname, in_db, index_content = rows[att_id]
        assert name.startswith("anhang-%d." % att_id) and mimetype == mime and index_content is None
        assert checksum == hashlib.sha1(placeholder[mime]).hexdigest()
        if in_db:
            assert store_fname is None
        else:
            assert (dst / store_fname).read_bytes() == placeholder[mime]
    # kept files are hard links of the source files
    for name in ("logo.png", "stuhl.png"):
        fname = db.value("SELECT store_fname FROM ir_attachment WHERE name = %s", (name,))
        assert (dst / fname).stat().st_ino == (db.src_filestore / fname).stat().st_ino
    content = b"".join(p.read_bytes() for p in dst.rglob("*") if p.is_file())
    assert b"erika" not in content and b"PNG-ERIKA" not in content
    assert protocol["attachments"]["replaced"] == 3 and protocol["attachments"]["deleted"] == 1


def test_neutralisation(done):
    db, protocol, *_ = done
    assert dict(db.query("SELECT id, active FROM ir_cron")) == {1: True, 2: False}
    assert db.query("SELECT active, smtp_user, smtp_pass FROM ir_mail_server WHERE smtp_host <> 'invalid'") == [
        (False, None, None)
    ]
    assert db.query('SELECT active, "user", password FROM fetchmail_server') == [(False, None, None)]
    assert dict(db.query("SELECT name, state FROM payment_provider")) == {"Stripe": "disabled", "Demo": "test"}
    assert "kunde-ag" not in db.value("SELECT webhook_url FROM ir_act_server WHERE state = 'webhook'")
    assert db.value("SELECT count(*) FROM ir_config_parameter WHERE key = 'web.base.url'") == 0
    assert protocol["neutralize"]["mode"] == "catalog"


def test_protocol_has_no_clear_values(done):
    _db, protocol, out, _dst = done
    text = json.dumps(protocol, ensure_ascii=False)
    for value in ORIGINALS:
        assert value not in text and value not in out, value
    # no pseudonyms either: the protocol holds counts and names only
    assert ".invalid\"" not in text and "Firma " not in text


def test_key_never_stored(make_db, run_cli, tmp_path, monkeypatch):
    pattern = bytes(range(101, 133))
    real = keyed.os.urandom
    monkeypatch.setattr(keyed.os, "urandom", lambda n: pattern if n == 32 else real(n))
    hashers = []

    class Spy(keyed.KeyedHasher):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            hashers.append(self)

    monkeypatch.setattr(cli, "KeyedHasher", Spy)
    db = make_db()
    code, protocol, out = run_cli(db, *_filestore_args(db, tmp_path))
    assert code == 0
    assert len(hashers) == 1 and bytes(hashers[0]._key) == bytes(32)
    forms = [pattern, pattern.hex().encode(), base64.b64encode(pattern), pattern.hex().upper().encode()]
    blobs = {
        "protocol": json.dumps(protocol).encode(),
        "output": out.encode(),
        "dump": db.dump(),
        "filestore": b"".join(p.read_bytes() for p in (tmp_path / "dst").rglob("*") if p.is_file()),
    }
    for where, blob in blobs.items():
        for form in forms:
            assert form not in blob, where


def test_gate_fails_on_residual_email(make_db, run_cli):
    db = make_db()
    db.query("UPDATE sale_order SET note = '<p>Rückfragen an erika@kunde-ag.de</p>'")
    code, protocol, out = run_cli(db)
    assert code == cli.EXIT_GATE and protocol["result"] == "pruefung_fehlgeschlagen"
    hits = [h for h in protocol["gate"]["residual"] if h["status"] == "fehler"]
    assert hits == [{"table": "sale_order", "column": "note", "kind": "email", "count": 1,
                     "allowed": False, "status": "fehler"}]
    assert "Restdaten: sale_order.note" in out and "erika" not in out
    assert db.value("SELECT count(*) FROM ir_config_parameter WHERE key = 'zebroo.pseudonymized'") == 0


def test_gate_fails_on_residual_iban(make_db, run_cli):
    db = make_db()
    db.query("UPDATE sale_order SET note = 'Bitte auf DE44 5001 0517 5407 3249 31 zahlen'")
    code, protocol, _out = run_cli(db)
    assert code == cli.EXIT_GATE
    assert [(h["table"], h["kind"]) for h in protocol["gate"]["residual"] if h["status"] == "fehler"] == [
        ("sale_order", "iban")
    ]


def test_allow_column(make_db, run_cli):
    db = make_db()
    db.query("UPDATE sale_order SET note = 'erika@kunde-ag.de'")
    code, protocol, _out = run_cli(db, "--allow-column", "sale_order.note")
    assert code == cli.EXIT_OK
    assert protocol["gate"]["residual"][0]["status"] == "erlaubt"
    assert protocol["allow_columns"] == ["sale_order.note"]


def test_precheck_wrong_confirm(make_db, run_cli):
    db = make_db()
    code, protocol, _out = run_cli(db, confirm="produktion")
    assert code == cli.EXIT_PRECHECK and protocol["result"] == "vorpruefung"
    assert db.value("SELECT name FROM res_partner WHERE id = 3") == "Erika Mustermann"


def test_precheck_target_not_empty(make_db, run_cli, tmp_path):
    db = make_db()
    (tmp_path / "dst").mkdir()
    (tmp_path / "dst" / "alt").write_text("x")
    code, _protocol, _out = run_cli(db, *_filestore_args(db, tmp_path))
    assert code == cli.EXIT_PRECHECK


def test_error_rolls_back(make_db, run_cli, tmp_path):
    from odoo_pseudonymize.catalog import CATALOG_DIR

    catalog_dir = tmp_path / "catalog"
    catalog_dir.mkdir()
    for f in CATALOG_DIR.glob("*.yaml"):
        (catalog_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    common = (catalog_dir / "common.yaml").read_text(encoding="utf-8")
    broken = "rules:\n  - {model: product.template, table: product_template, field: name, rule: recompute, sql: \"UPDATE product_template SET name = to_jsonb(1/0)\"}\n"
    (catalog_dir / "common.yaml").write_text(common.replace("rules:\n", broken, 1), encoding="utf-8")
    db = make_db()
    code, protocol, out = run_cli(db, "--catalog-dir", str(catalog_dir))
    assert code == cli.EXIT_ERROR and protocol["error"]["type"] == "DivisionByZero", protocol["error"]
    assert "Erika" not in out
    assert db.value("SELECT name FROM res_partner WHERE id = 3") == "Erika Mustermann"
    assert db.value("SELECT count(*) FROM mail_mail") == 1
