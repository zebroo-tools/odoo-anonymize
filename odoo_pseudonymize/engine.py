# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Apply the catalog rules to the working copy.

Order: delete -> pseudo_*/clear/fixed -> recompute. Row rules of one table run
in a single pass, so all columns of a row are rewritten from the original
values together. Original e-mail addresses, IBANs and phone numbers of the
replaced values are kept in memory as needles for the residual-data scan.
"""

import re
from collections import OrderedDict

from psycopg2 import sql
from psycopg2.extras import Json, execute_values

from .db import OWN_PARTNERS_SQL
from .generators import EMAIL_RE, GENERATORS, is_reserved_email, looks_like_iban, pseudo_zip_city

BATCH = 2000
MISSING = "nicht vorhanden"


class Needles:
    """Original values to search for after the replacement (memory only)."""

    def __init__(self):
        self.email = set()
        self.iban = set()
        self.phone = set()

    def add(self, kind, value):
        if not value or not isinstance(value, str):
            return
        if kind == "email":
            for match in EMAIL_RE.findall(value):
                match = match.lower()
                # Pseudonyms and placeholder addresses are no personal data.
                if not is_reserved_email(match):
                    self.email.add(match)
        elif kind == "iban":
            compact = re.sub(r"\s+", "", value).upper()
            if looks_like_iban(compact):
                self.iban.add(compact)
        elif kind == "phone":
            digits = re.sub(r"\D", "", value)
            if len(digits) >= 6:
                self.phone.add(digits)

    def discard(self, kind, values):
        target = getattr(self, kind)
        for value in values:
            target.discard(value)

    def clear(self):
        self.email.clear()
        self.iban.clear()
        self.phone.clear()


def _cond(rule, with_params=True):
    """SQL condition (trusted catalog SQL) that selects the rows to treat.

    With ``with_params`` a literal ``%`` is doubled, because the query is
    executed with parameters.
    """
    parts = []
    if rule.opt("where"):
        parts.append("(%s)" % rule.opt("where"))
    own = rule.opt("exclude_own_company")
    if own:
        parts.append(
            "(t.%s IS NULL OR t.%s NOT IN (%s))" % (own, own, OWN_PARTNERS_SQL)
        )
    cond = " AND ".join(parts) or "TRUE"
    return cond.replace("%", "%%") if with_params else cond


def _fit(column, value):
    if isinstance(value, str) and column.max_length and len(value) > column.max_length:
        return value[: column.max_length]
    return value


def _empty_value(column):
    if column.nullable:
        return None
    if column.is_text:
        return ""
    if column.is_jsonb:
        return Json({})
    raise ValueError("cannot clear NOT NULL column %s" % column.name)


class Engine:
    def __init__(self, cr, schema, catalog, hasher, protocol, needles):
        self.cr = cr
        self.schema = schema
        self.catalog = catalog
        self.hasher = hasher
        self.protocol = protocol
        self.needles = needles
        # HMAC digest of an e-mail address -> pseudonym of the owner's name
        self._email_names = {}
        # generated bank account pseudonyms, for the bank check of the gate
        self.generated_ibans = set()

    # -- helpers ---------------------------------------------------------
    def _record(self, rule, rows, status="ok"):
        self.protocol.add_rule(rule, rows, status)

    def _present(self, rule, *extra_columns):
        if not self.schema.has_table(rule.table):
            return False
        if rule.field == "*":
            return True
        needed = [rule.field] + [c for c in extra_columns if c]
        return all(self.schema.has_column(rule.table, c) for c in needed)

    def _fmt(self, text, rule):
        return text.format(table=rule.table, **self.catalog.vars)

    # -- phases ----------------------------------------------------------
    def run(self):
        for rule in self.catalog.phase("delete"):
            self._delete(rule)
        self._row_rules()
        for rule in self.catalog.phase("clear", "fixed"):
            if rule.rule == "clear":
                self._clear(rule)
            else:
                self._fixed(rule)
        for rule in self.catalog.phase("recompute"):
            self._recompute(rule)

    def _delete(self, rule):
        if not self._present(rule):
            self._record(rule, 0, MISSING)
            return
        query = sql.SQL("DELETE FROM {} t WHERE " + _cond(rule, with_params=False)).format(sql.Identifier(rule.table))
        self.cr.execute(query)
        self._record(rule, self.cr.rowcount)

    def _clear(self, rule):
        if not self._present(rule):
            self._record(rule, 0, MISSING)
            return
        column = self.schema.column(rule.table, rule.field)
        if "value" in rule.options:
            value = rule.opt("value")
            value = Json(value) if column.is_jsonb and value is not None else value
        else:
            value = _empty_value(column)
        query = sql.SQL(
            "UPDATE {tbl} t SET {col} = %(v)s WHERE " + _cond(rule) + " AND t.{col} IS DISTINCT FROM %(v)s"
        ).format(tbl=sql.Identifier(rule.table), col=sql.Identifier(rule.field))
        self.cr.execute(query, {"v": value})
        self._record(rule, self.cr.rowcount)

    def _fixed(self, rule):
        if not self._present(rule):
            self._record(rule, 0, MISSING)
            return
        if "sql" in rule.options:
            expr = sql.SQL("(" + self._fmt(rule.opt("sql"), rule) + ")")
            params = {}
        else:
            expr = sql.SQL("%(v)s")
            params = {"v": rule.opt("value")}
        query = sql.SQL(
            "UPDATE {tbl} t SET {col} = {e} WHERE " + _cond(rule) + " AND t.{col} IS DISTINCT FROM {e}"
        ).format(tbl=sql.Identifier(rule.table), col=sql.Identifier(rule.field), e=expr)
        self.cr.execute(query, params)
        self._record(rule, self.cr.rowcount)

    def _recompute(self, rule):
        if not self._present(rule, *(rule.opt("requires") or [])):
            self._record(rule, 0, MISSING)
            return
        self.cr.execute(self._fmt(rule.opt("sql"), rule))
        self._record(rule, max(self.cr.rowcount, 0))

    # -- row rules -------------------------------------------------------
    def _row_rules(self):
        groups = OrderedDict()
        for rule in self.catalog.phase(*(set(GENERATORS) | {"pseudo_zip_city"})):
            groups.setdefault(rule.table, []).append(rule)
        # Tables that define name_from go first, so that e-mail addresses in
        # other tables find the pseudonym of their owner's name.
        ordered = sorted(
            groups.items(),
            key=lambda item: not any(r.opt("name_from") for r in item[1]),
        )
        for table, rules in ordered:
            present = []
            for rule in rules:
                extra = (rule.opt("city_field"), rule.opt("company_column"), rule.opt("name_from"))
                if self._present(rule, *extra):
                    present.append(rule)
                else:
                    self._record(rule, 0, MISSING)
            if present:
                self._table_pass(table, present)

    def _table_pass(self, table, rules):
        schema = self.schema
        read_cols = []
        for rule in rules:
            for col in (rule.field, rule.opt("city_field"), rule.opt("company_column"), rule.opt("name_from")):
                if col and col not in read_cols:
                    read_cols.append(col)
        select = sql.SQL("SELECT t.id, {cols}, {conds} FROM {tbl} t WHERE t.id > %s ORDER BY t.id LIMIT %s").format(
            cols=sql.SQL(", ").join(sql.SQL("t.{}").format(sql.Identifier(c)) for c in read_cols),
            conds=sql.SQL(", ").join(sql.SQL(_cond(r)) for r in rules),
            tbl=sql.Identifier(table),
        )
        counts = {id(r): 0 for r in rules}
        last_id = 0
        while True:
            self.cr.execute(select, (last_id, BATCH))
            rows = self.cr.fetchall()
            if not rows:
                break
            last_id = rows[-1][0]
            updates = {}
            for row in rows:
                rec_id = row[0]
                values = dict(zip(read_cols, row[1:1 + len(read_cols)]))
                flags = row[1 + len(read_cols):]
                new_values = {}
                for rule, active in zip(rules, flags):
                    if not active:
                        continue
                    changed = self._apply(rule, rec_id, values, new_values)
                    if changed:
                        counts[id(rule)] += 1
                for col, value in new_values.items():
                    if value != values.get(col):
                        updates.setdefault(col, []).append((rec_id, value))
            for col, pairs in updates.items():
                self._write(table, schema.column(table, col), pairs)
        for rule in rules:
            self._record(rule, counts[id(rule)])

    def _apply(self, rule, rec_id, values, new_values):
        """Compute new values for one rule and row; return True on change."""
        if rule.rule == "pseudo_zip_city":
            zip_col, city_col = rule.field, rule.opt("city_field")
            old_zip, old_city = values.get(zip_col), values.get(city_col)
            if not old_zip and not old_city:
                return False
            new_zip, new_city = pseudo_zip_city(self.hasher, old_zip, old_city)
            new_values[zip_col] = new_zip if old_zip else old_zip
            new_values[city_col] = new_city if old_city else old_city
            return (new_zip, new_city) != (old_zip, old_city)

        generator, kind = GENERATORS[rule.rule]
        if rule.rule == "pseudo_name" and rule.opt("company_column") and values.get(rule.opt("company_column")):
            generator = GENERATORS["pseudo_company"][0]
        old = values.get(rule.field)
        if old in (None, "", {}):
            return False

        def one(value):
            if not value:
                return value
            if kind:
                self.needles.add(kind, value)
            ctx = {"row_id": rec_id, "keep": self.catalog.login_keep}
            if rule.rule == "pseudo_email":
                ctx["name"] = self._email_owner(rule, value, new_values)
            result = generator(self.hasher, value, **ctx)
            if rule.rule == "pseudo_iban":
                self.generated_ibans.add(result)
            return result

        new = {k: one(v) for k, v in old.items()} if isinstance(old, dict) else one(old)
        new_values[rule.field] = new
        return new != old

    def _email_owner(self, rule, email, new_values):
        key = self.hasher.digest("email", email)
        name_col = rule.opt("name_from")
        if name_col and new_values.get(name_col) and key not in self._email_names:
            self._email_names[key] = new_values[name_col]
        return self._email_names.get(key)

    def _write(self, table, column, pairs):
        if column.is_jsonb:
            pairs = [(i, Json(v) if v is not None else None) for i, v in pairs]
        else:
            pairs = [(i, _fit(column, v)) for i, v in pairs]
        query = sql.SQL(
            "UPDATE {tbl} t SET {col} = v.new::{typ} FROM (VALUES %s) AS v(id, new) WHERE t.id = v.id"
        ).format(
            tbl=sql.Identifier(table),
            col=sql.Identifier(column.name),
            typ=sql.SQL(column.sql_type),
        )
        execute_values(self.cr, query.as_string(self.cr), pairs, page_size=BATCH)
