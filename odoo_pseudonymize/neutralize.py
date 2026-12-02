# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Neutralisation like ``odoo neutralize``.

With an addons path, the ``data/neutralize.sql`` files of all installed
modules run, as Odoo does it (``odoo/modules/neutralize.py``). Without one,
the fallback statements of the catalog run. Both ways add the steps that
every run needs: clear stored mail credentials and the base URL, and set the
marker parameter.
"""

import datetime
from pathlib import Path

from psycopg2 import sql

EXTRA_STEPS = (
    # Not in Odoo's neutralize: stored credentials of outgoing/incoming mail.
    ("ir_mail_server", "smtp_user", None),
    ("ir_mail_server", "smtp_pass", None),
    ("fetchmail_server", "user", None),
    ("fetchmail_server", "password", None),
)


def installed_modules(cr):
    cr.execute(
        "SELECT name FROM ir_module_module WHERE state IN ('installed', 'to upgrade', 'to remove') ORDER BY name"
    )
    return [row[0] for row in cr.fetchall()]


def _module_scripts(cr, addons_paths):
    scripts = []
    for module in installed_modules(cr):
        for base in addons_paths:
            path = Path(base) / module / "data" / "neutralize.sql"
            if path.is_file():
                scripts.append((module, path))
                break
    return scripts


def run(cr, schema, catalog, protocol, addons_paths=None):
    done = []
    if addons_paths:
        scripts = _module_scripts(cr, addons_paths)
        if not scripts:
            raise RuntimeError("no neutralize.sql found in the addons path")
        for module, path in scripts:
            cr.execute(path.read_text(encoding="utf-8"))
            done.append("module:%s" % module)
        mode = "addons"
    else:
        for item in catalog.neutralize:
            table = item.get("table")
            if table and not schema.has_table(table):
                continue
            cr.execute(item["sql"])
            done.append(item["name"])
        mode = "catalog"

    for table, column, value in EXTRA_STEPS:
        if schema.has_column(table, column):
            cr.execute(
                sql.SQL("UPDATE {} SET {} = %s WHERE {} IS NOT NULL").format(
                    sql.Identifier(table), sql.Identifier(column), sql.Identifier(column)
                ),
                (value,),
            )
            done.append("clear:%s.%s" % (table, column))
    cr.execute("DELETE FROM ir_config_parameter WHERE key = 'web.base.url'")
    done.append("clear:web.base.url")
    protocol.data["neutralize"] = {"mode": mode, "steps": done}
    return done


def mark(cr, today=None):
    """Set the marker parameter; only called after the gate passed."""
    value = (today or datetime.date.today()).isoformat()
    cr.execute(
        "INSERT INTO ir_config_parameter (key, value) VALUES ('zebroo.pseudonymized', %s) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
        (value,),
    )
