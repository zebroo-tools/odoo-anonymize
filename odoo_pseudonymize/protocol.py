# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""JSON protocol of one run.

It holds counts, names of tables/columns/rules and timings only. It never
holds a value from the database: no original, no pseudonym, no key.
"""

import datetime
import json
import time
import uuid
from contextlib import contextmanager

from . import __version__


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


class Protocol:
    def __init__(self):
        self.data = {
            "run_id": str(uuid.uuid4()),
            "tool_version": __version__,
            "started": _now(),
            "finished": None,
            "result": None,
            "exit_code": None,
            "odoo_version": None,
            "catalog": None,
            "steps": [],
            "rules": [],
            "attachments": None,
            "neutralize": None,
            "gate": {"checks": [], "residual": [], "passed": None},
            "allow_columns": [],
            "error": None,
        }

    @contextmanager
    def step(self, name):
        start = time.monotonic()
        entry = {"step": name, "seconds": None}
        self.data["steps"].append(entry)
        try:
            yield
        finally:
            entry["seconds"] = round(time.monotonic() - start, 3)

    def add_rule(self, rule, rows, status):
        self.data["rules"].append(
            {
                "model": rule.model,
                "table": rule.table,
                "field": rule.field if rule.field != "*" else "alle",
                "rule": rule.rule,
                "rows": rows,
                "status": status,
            }
        )

    def fail(self, exc):
        """Record an error without its message: driver messages may contain values."""
        self.data["error"] = {
            "type": type(exc).__name__,
            "pgcode": getattr(exc, "pgcode", None),
        }

    def finish(self, result, exit_code):
        self.data["finished"] = _now()
        self.data["result"] = result
        self.data["exit_code"] = exit_code

    def dumps(self):
        return json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=False)

    def write(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.dumps())
            fh.write("\n")
