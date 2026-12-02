# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Small helpers for schema lookups on the working copy."""

from dataclasses import dataclass

TEXT_TYPES = ("character varying", "text", "character")

OWN_PARTNERS_SQL = "SELECT partner_id FROM res_company WHERE partner_id IS NOT NULL"


@dataclass(frozen=True)
class Column:
    name: str
    data_type: str
    sql_type: str
    nullable: bool
    max_length: int

    @property
    def is_text(self):
        return self.data_type in TEXT_TYPES

    @property
    def is_jsonb(self):
        return self.data_type == "jsonb"


class Schema:
    """Cached view of the public schema."""

    def __init__(self, cr):
        self.cr = cr
        self._columns = {}
        cr.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        )
        self.tables = {row[0] for row in cr.fetchall()}

    def has_table(self, table):
        return table in self.tables

    def columns(self, table):
        if table not in self._columns:
            self.cr.execute(
                """
                SELECT c.column_name, c.data_type,
                       format_type(a.atttypid, a.atttypmod),
                       c.is_nullable = 'YES', c.character_maximum_length
                  FROM information_schema.columns c
                  JOIN pg_attribute a
                    ON a.attrelid = ('public.' || quote_ident(c.table_name))::regclass
                   AND a.attname = c.column_name
                 WHERE c.table_schema = 'public' AND c.table_name = %s
                """,
                (table,),
            )
            self._columns[table] = {
                row[0]: Column(row[0], row[1], row[2], row[3], row[4] or 0)
                for row in self.cr.fetchall()
            }
        return self._columns[table]

    def column(self, table, column):
        return self.columns(table).get(column) if self.has_table(table) else None

    def has_column(self, table, column):
        return self.column(table, column) is not None


def odoo_series(cr):
    """Major series of the installed base module, e.g. ``19.0``."""
    cr.execute("SELECT latest_version FROM ir_module_module WHERE name = 'base'")
    row = cr.fetchone()
    if not row or not row[0]:
        return None
    parts = row[0].split(".")
    if len(parts) < 2:
        return None
    return "%s.%s" % (parts[0], parts[1])
