# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Command line: pseudonymise one temporary copy of an Odoo database.

Exit codes: 0 done and gate passed, 1 unexpected error (rolled back),
2 precheck or usage error (nothing changed), 3 gate failed (work committed,
no marker set, the copy must not be handed over).
"""

import argparse
import sys
from pathlib import Path

import psycopg2

from . import __version__, attachments, gate, neutralize
from .catalog import CatalogError, available_series, load_catalog
from .db import Schema, odoo_series
from .engine import Engine, Needles
from .keyed import KeyedHasher
from .protocol import Protocol

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_PRECHECK = 2
EXIT_GATE = 3


class PrecheckError(Exception):
    pass


def build_parser():
    parser = argparse.ArgumentParser(
        prog="odoo-pseudonymize",
        description="Pseudonymise a temporary copy of an Odoo database (never the original).",
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--db", help="database name; host/user/password come from the PG* environment")
    target.add_argument("--dsn", help="libpq connection string")
    parser.add_argument(
        "--confirm-copy",
        required=True,
        metavar="DB",
        help="repeat the database name to confirm it is a disposable copy",
    )
    parser.add_argument("--protocol", type=Path, help="path of the JSON protocol (default: ./pseudonymize-<run id>.json)")
    parser.add_argument("--src-filestore", type=Path, help="filestore of the source database (read only)")
    parser.add_argument("--dst-filestore", type=Path, help="new, empty filestore for the copy")
    parser.add_argument(
        "--addons-path",
        action="append",
        default=[],
        help="Odoo addons directory; runs the modules' data/neutralize.sql (repeatable)",
    )
    parser.add_argument("--catalog-dir", type=Path, help="directory with the field catalogs")
    parser.add_argument(
        "--allow-column",
        action="append",
        default=[],
        metavar="TABLE.COLUMN",
        help="residual-scan hits in this column do not fail the gate (repeatable)",
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    return parser


def _log(message):
    print(message, file=sys.stderr)


def _connect(args):
    if args.dsn:
        return psycopg2.connect(args.dsn)
    return psycopg2.connect(dbname=args.db)


def _mail_body_placeholder(catalog):
    for rule in catalog.rules:
        if rule.table == "mail_message" and rule.field == "body" and rule.rule == "clear":
            return rule.opt("value")
    return None


def _gate(cr, schema, catalog, engine, needles, allow_columns, protocol):
    checks = gate.fixed_checks(cr, schema, catalog, _mail_body_placeholder(catalog))
    checks.append(gate.bank_check(cr, schema, engine.generated_ibans))
    own_emails, own_ibans = gate.own_company_values(cr, schema)
    needles.discard("email", own_emails)
    needles.discard("iban", own_ibans)
    residual = gate.residual_scan(cr, needles, allow_columns)
    blocking = [h for h in residual if h["kind"] in ("email", "iban") and not h["allowed"]]
    for hit in residual:
        hit["status"] = "fehler" if hit in blocking else ("erlaubt" if hit["allowed"] else "warnung")
    passed = not blocking and all(c["status"] != "fehler" for c in checks)
    protocol.data["gate"] = {"checks": checks, "residual": residual, "passed": passed}
    return passed


def run(args, protocol):
    """Run all steps; return the exit code. The caller writes the protocol."""
    protocol.data["allow_columns"] = sorted(args.allow_column)
    if args.dst_filestore and not args.src_filestore:
        raise PrecheckError("--dst-filestore needs --src-filestore")
    if args.dst_filestore:
        try:
            attachments.check_target_dir(args.dst_filestore)
        except ValueError as exc:
            raise PrecheckError(str(exc)) from None

    conn = _connect(args)
    hasher = KeyedHasher()
    needles = Needles()
    try:
        if conn.info.dbname != args.confirm_copy:
            raise PrecheckError("--confirm-copy does not match the connected database")
        cr = conn.cursor()
        series = odoo_series(cr)
        protocol.data["odoo_version"] = series
        if not series:
            raise PrecheckError("cannot detect the Odoo version (ir_module_module base)")
        try:
            catalog = load_catalog(series, args.catalog_dir)
        except CatalogError as exc:
            raise PrecheckError("%s (available: %s)" % (exc, ", ".join(available_series(args.catalog_dir)))) from None
        protocol.data["catalog"] = {"series": series, "digest": catalog.digest, "rules": len(catalog.rules)}
        schema = Schema(cr)
        if not schema.has_table("res_partner") or not schema.has_table("ir_attachment"):
            raise PrecheckError("database does not look like an Odoo database")

        try:
            engine = Engine(cr, schema, catalog, hasher, protocol, needles)
            with protocol.step("regeln"):
                engine.run()
            with protocol.step("anhaenge"):
                attachments.process(cr, catalog, protocol, args.src_filestore, args.dst_filestore)
            with protocol.step("neutralisierung"):
                neutralize.run(cr, schema, catalog, protocol, args.addons_path or None)
        finally:
            # The key is not needed after the replacement. The gate only
            # compares against needles and generated pseudonyms.
            hasher.discard()

        with protocol.step("pruefung"):
            passed = _gate(cr, schema, catalog, engine, needles, args.allow_column, protocol)
        if passed:
            neutralize.mark(cr)
            conn.commit()
            return EXIT_OK
        conn.commit()
        return EXIT_GATE
    except BaseException:
        conn.rollback()
        raise
    finally:
        hasher.discard()
        needles.clear()
        conn.close()


def main(argv=None):
    args = build_parser().parse_args(argv)
    protocol = Protocol()
    path = args.protocol or Path("pseudonymize-%s.json" % protocol.data["run_id"])
    try:
        code = run(args, protocol)
    except PrecheckError as exc:
        protocol.fail(exc)
        # Precheck texts are written by this tool and hold no row values.
        protocol.data["error"]["message"] = str(exc)
        _log("Abbruch vor der Bearbeitung: %s" % exc)
        code = EXIT_PRECHECK
    except Exception as exc:  # noqa: BLE001 - every error must end in the protocol
        protocol.fail(exc)
        # The message is not printed: driver messages may quote row values.
        _log("Fehler: %s (pgcode %s), Änderungen zurückgerollt" % (type(exc).__name__, getattr(exc, "pgcode", None)))
        code = EXIT_ERROR
    result = {EXIT_OK: "ok", EXIT_GATE: "pruefung_fehlgeschlagen", EXIT_PRECHECK: "vorpruefung", EXIT_ERROR: "fehler"}[code]
    protocol.finish(result, code)
    protocol.write(path)
    if code == EXIT_GATE:
        for check in protocol.data["gate"]["checks"]:
            if check["status"] == "fehler":
                _log("Prüfung fehlgeschlagen: %s (%d)" % (check["check"], check["count"]))
        for hit in protocol.data["gate"]["residual"]:
            if hit["status"] == "fehler":
                _log("Restdaten: %s.%s (%s, %d)" % (hit["table"], hit["column"], hit["kind"], hit["count"]))
    _log("Ergebnis: %s, Protokoll: %s" % (result, path))
    return code
