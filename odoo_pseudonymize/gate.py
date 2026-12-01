# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Gate before the transfer: fixed checks plus the residual-data scan.

The protocol only gets counts per check, table and column, never a value.
"""

import re

from psycopg2 import sql
from psycopg2.extras import execute_values

from .attachments import keep_condition, placeholder_checksums
from .db import OWN_PARTNERS_SQL
from .generators import PSEUDO_DOMAIN

EMAIL_SQL_RE = r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}"
IBAN_SQL_RE = r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}"
PHONE_SQL_RE = r"\+?[0-9][0-9 /().-]{4,}[0-9]"


def _count(cr, query, params=None):
    cr.execute(query, params)
    return cr.fetchone()[0]


def fixed_checks(cr, schema, catalog, mail_body):
    """Checks of concept 5.2; each returns the number of offending rows."""
    checks = []

    def add(name, table, query, params=None, columns=()):
        if not schema.has_table(table) or not all(schema.has_column(table, c) for c in columns):
            checks.append({"check": name, "count": 0, "status": "nicht vorhanden"})
            return
        n = _count(cr, query, params)
        checks.append({"check": name, "count": n, "status": "ok" if n == 0 else "fehler"})

    domain = "%%@" + PSEUDO_DOMAIN
    add(
        "res_partner.email ohne @%s (ohne eigene Firma)" % PSEUDO_DOMAIN,
        "res_partner",
        "SELECT count(*) FROM res_partner WHERE email IS NOT NULL AND email <> '' "
        "AND lower(email) NOT LIKE %%s AND id NOT IN (%s)" % OWN_PARTNERS_SQL,
        (domain,),
        ("email",),
    )
    add(
        "res_users.login außerhalb des Musters",
        "res_users",
        "SELECT count(*) FROM res_users WHERE login !~ %s AND NOT login = ANY(%s)",
        (r"^user[0-9]+@" + re.escape(PSEUDO_DOMAIN) + "$", list(catalog.login_keep)),
        ("login",),
    )
    add("mail_mail Zeilen", "mail_mail", "SELECT count(*) FROM mail_mail")
    add("mail_tracking_value Zeilen", "mail_tracking_value", "SELECT count(*) FROM mail_tracking_value")
    add(
        "mail_message.body ungleich Platzhalter",
        "mail_message",
        "SELECT count(*) FROM mail_message WHERE body IS DISTINCT FROM %s",
        (mail_body,),
        ("body",),
    )
    keep = keep_condition(catalog).replace("%", "%%")
    add(
        "ir_attachment binär, nicht erhalten, kein Platzhalter",
        "ir_attachment",
        "SELECT count(*) FROM ir_attachment WHERE type = 'binary' AND NOT %s "
        "AND (checksum IS NULL OR NOT checksum = ANY(%%s))" % keep,
        (placeholder_checksums(),),
    )
    add(
        "ir_cron aktiv (ohne base.autovacuum_job)",
        "ir_cron",
        "SELECT count(*) FROM ir_cron WHERE active AND id NOT IN ("
        "SELECT res_id FROM ir_model_data WHERE model = 'ir.cron' "
        "AND module = 'base' AND name = 'autovacuum_job')",
    )
    add(
        "ir_mail_server aktiv (ohne Dummy 'invalid')",
        "ir_mail_server",
        "SELECT count(*) FROM ir_mail_server WHERE active AND smtp_host IS DISTINCT FROM 'invalid'",
    )
    add(
        "fetchmail_server aktiv",
        "fetchmail_server",
        "SELECT count(*) FROM fetchmail_server WHERE active",
        columns=("active",),
    )
    return checks


def bank_check(cr, schema, generated_ibans):
    """res_partner_bank.acc_number must be one of the generated pseudonyms."""
    name = "res_partner_bank.acc_number ungleich Pseudonym (ohne eigene Firma)"
    if not schema.has_column("res_partner_bank", "acc_number"):
        return {"check": name, "count": 0, "status": "nicht vorhanden"}
    n = _count(
        cr,
        "SELECT count(*) FROM res_partner_bank WHERE acc_number IS NOT NULL AND acc_number <> '' "
        "AND NOT acc_number = ANY(%%s) AND partner_id NOT IN (%s)" % OWN_PARTNERS_SQL,
        (list(generated_ibans),),
    )
    return {"check": name, "count": n, "status": "ok" if n == 0 else "fehler"}


def own_company_values(cr, schema):
    """E-mail addresses and IBANs of the own company; they stay on purpose."""
    emails, ibans = set(), set()
    if schema.has_column("res_partner", "email"):
        cr.execute("SELECT lower(email) FROM res_partner WHERE email IS NOT NULL AND id IN (%s)" % OWN_PARTNERS_SQL)
        emails.update(r[0] for r in cr.fetchall())
    if schema.has_column("res_company", "email"):
        cr.execute("SELECT lower(email) FROM res_company WHERE email IS NOT NULL")
        emails.update(r[0] for r in cr.fetchall())
    if schema.has_column("res_partner_bank", "acc_number"):
        cr.execute(
            "SELECT upper(regexp_replace(acc_number, '\\s', '', 'g')) FROM res_partner_bank "
            "WHERE partner_id IN (%s)" % OWN_PARTNERS_SQL
        )
        ibans.update(r[0] for r in cr.fetchall())
    return emails, ibans


def _text_columns(cr):
    cr.execute(
        """
        SELECT c.table_name, c.column_name, c.data_type
          FROM information_schema.columns c
          JOIN information_schema.tables t
            ON t.table_schema = c.table_schema AND t.table_name = c.table_name
         WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE'
           AND c.data_type IN ('character varying', 'text', 'character', 'jsonb')
         ORDER BY c.table_name, c.column_name
        """
    )
    return cr.fetchall()


def residual_scan(cr, needles, allow_columns=()):
    """Search the original values in all text and jsonb columns.

    Returns a list of hits ``{table, column, kind, count, allowed}``. Needles
    are loaded into temporary tables, which are never part of a dump and are
    dropped at the end of the transaction.
    """
    cr.execute("CREATE TEMP TABLE _pz_email (v text PRIMARY KEY) ON COMMIT DROP")
    cr.execute("CREATE TEMP TABLE _pz_iban (v text PRIMARY KEY, p15 text) ON COMMIT DROP")
    cr.execute("CREATE TEMP TABLE _pz_phone (v text PRIMARY KEY) ON COMMIT DROP")
    if needles.email:
        execute_values(cr, "INSERT INTO _pz_email (v) VALUES %s", [(v,) for v in needles.email])
    if needles.iban:
        execute_values(cr, "INSERT INTO _pz_iban (v, p15) VALUES %s", [(v, v[:15]) for v in needles.iban])
    if needles.phone:
        execute_values(cr, "INSERT INTO _pz_phone (v) VALUES %s", [(v,) for v in needles.phone])
    cr.execute("CREATE INDEX ON _pz_iban (p15)")
    cr.execute("ANALYZE _pz_email; ANALYZE _pz_iban; ANALYZE _pz_phone")

    hits = []
    allow = set(allow_columns)
    kinds = [k for k in ("email", "iban", "phone") if getattr(needles, k)]
    if not kinds:
        return hits
    for table, column, data_type in _text_columns(cr):
        if table.startswith("_pz_"):
            continue
        col = sql.SQL("t.{}::text" if data_type == "jsonb" else "t.{}").format(sql.Identifier(column))
        tbl = sql.Identifier(table)
        for kind in kinds:
            if kind == "email":
                query = sql.SQL(
                    "SELECT count(*) FROM (SELECT lower((regexp_matches({col}, %s, 'gi'))[1]) AS m "
                    "FROM {tbl} t WHERE {col} LIKE '%%@%%') x JOIN _pz_email n ON n.v = x.m"
                ).format(col=col, tbl=tbl)
                params = ("(" + EMAIL_SQL_RE + ")",)
            elif kind == "iban":
                query = sql.SQL(
                    "SELECT count(*) FROM (SELECT (regexp_matches(upper(regexp_replace({col}, '\\s', '', 'g')), %s, 'g'))[1] AS m "
                    "FROM {tbl} t WHERE {col} ~ '[0-9]{{2}}') x "
                    "JOIN _pz_iban n ON n.p15 = left(x.m, 15) AND x.m LIKE n.v || '%%'"
                ).format(col=col, tbl=tbl)
                params = ("(" + IBAN_SQL_RE + ")",)
            else:
                query = sql.SQL(
                    "SELECT count(*) FROM (SELECT regexp_replace((regexp_matches({col}, %s, 'g'))[1], '\\D', '', 'g') AS m "
                    "FROM {tbl} t WHERE {col} ~ '[0-9]{{6}}|[0-9][ /().-]') x JOIN _pz_phone n ON n.v = x.m"
                ).format(col=col, tbl=tbl)
                params = ("(" + PHONE_SQL_RE + ")",)
            cr.execute(query, params)
            n = cr.fetchone()[0]
            if n:
                key = "%s.%s" % (table, column)
                hits.append(
                    {"table": table, "column": column, "kind": kind, "count": n, "allowed": key in allow}
                )
    return hits
