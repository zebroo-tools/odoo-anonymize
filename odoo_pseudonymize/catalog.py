# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Field catalog: load, merge (``extends``) and validate the YAML files."""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .generators import GENERATORS

CATALOG_DIR = Path(__file__).parent / "catalog"

ROW_RULES = set(GENERATORS) | {"pseudo_zip_city"}
SQL_RULES = {"clear", "fixed", "delete", "recompute"}
RULES = ROW_RULES | SQL_RULES

COMMON_KEYS = {"model", "table", "field", "rule", "note", "where", "exclude_own_company"}
RULE_KEYS = {
    "pseudo_name": {"company_column"},
    "pseudo_email": {"name_from"},
    "pseudo_zip_city": {"city_field"},
    "clear": {"value"},
    "fixed": {"value", "sql"},
    "delete": set(),
    "recompute": {"sql", "requires"},
}
TOP_KEYS = {
    "extends", "odoo_version", "rules", "remove_rules", "attachments",
    "neutralize", "login_keep", "vars",
}


class CatalogError(Exception):
    pass


@dataclass
class Rule:
    model: str
    table: str
    field: str
    rule: str
    options: dict = field(default_factory=dict)

    @property
    def key(self):
        return "%s.%s" % (self.table, self.field)

    def opt(self, name, default=None):
        return self.options.get(name, default)


@dataclass
class Catalog:
    odoo_version: str
    rules: list
    attachments_delete: list
    attachments_keep: list
    neutralize: list
    login_keep: tuple
    vars: dict
    digest: str

    def phase(self, *names):
        return [r for r in self.rules if r.rule in names]


def _load_raw(path, seen):
    path = Path(path).resolve()
    if path in seen:
        raise CatalogError("extends loop at %s" % path.name)
    seen.add(path)
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise CatalogError("%s: top level must be a mapping" % path.name)
    unknown = set(data) - TOP_KEYS
    if unknown:
        raise CatalogError("%s: unknown keys %s" % (path.name, sorted(unknown)))
    parent = data.get("extends")
    if not parent:
        return data, [path]
    base, files = _load_raw(path.parent / parent, seen)
    merged = dict(base)
    rules = list(base.get("rules") or [])
    remove = set(data.get("remove_rules") or [])
    known = {"%s.%s" % (r.get("table"), r.get("field")) for r in rules}
    missing = remove - known
    if missing:
        raise CatalogError("%s: remove_rules not found: %s" % (path.name, sorted(missing)))
    rules = [r for r in rules if "%s.%s" % (r.get("table"), r.get("field")) not in remove]
    rules.extend(data.get("rules") or [])
    merged["rules"] = rules
    merged["vars"] = {**(base.get("vars") or {}), **(data.get("vars") or {})}
    for key in ("odoo_version", "login_keep"):
        if key in data:
            merged[key] = data[key]
    for key in ("neutralize",):
        merged[key] = list(base.get(key) or []) + list(data.get(key) or [])
    att = {k: list(v) for k, v in (base.get("attachments") or {}).items()}
    for k, v in (data.get("attachments") or {}).items():
        att.setdefault(k, []).extend(v)
    merged["attachments"] = att
    return merged, files + [path]


def _validate_rule(raw, idx):
    where = "rule #%d" % idx
    if not isinstance(raw, dict):
        raise CatalogError("%s: must be a mapping" % where)
    for key in ("model", "table", "rule"):
        if not raw.get(key):
            raise CatalogError("%s: missing %r" % (where, key))
    name = raw["rule"]
    if name not in RULES:
        raise CatalogError("%s (%s): unknown rule %r" % (where, raw["table"], name))
    if name != "delete" and not raw.get("field"):
        raise CatalogError("%s (%s): missing 'field'" % (where, raw["table"]))
    allowed = COMMON_KEYS | RULE_KEYS.get(name, set())
    unknown = set(raw) - allowed
    if unknown:
        raise CatalogError(
            "%s (%s.%s): option(s) %s not allowed for %s"
            % (where, raw["table"], raw.get("field"), sorted(unknown), name)
        )
    if name == "recompute" and not raw.get("sql"):
        raise CatalogError("%s (%s): recompute needs 'sql'" % (where, raw["table"]))
    if name == "pseudo_zip_city" and not raw.get("city_field"):
        raise CatalogError("%s (%s): pseudo_zip_city needs 'city_field'" % (where, raw["table"]))
    if name == "fixed" and ("value" in raw) == ("sql" in raw):
        raise CatalogError("%s (%s): fixed needs exactly one of 'value' or 'sql'" % (where, raw["table"]))
    options = {k: v for k, v in raw.items() if k not in ("model", "table", "field", "rule")}
    return Rule(raw["model"], raw["table"], raw.get("field") or "*", name, options)


def _validate_selection(items, section):
    out = []
    for idx, item in enumerate(items or []):
        if not isinstance(item, dict) or set(item) - {"name", "where"} or not item.get("where"):
            raise CatalogError("attachments.%s #%d: needs 'name' and 'where'" % (section, idx))
        out.append(item)
    return out


def load_catalog(series, catalog_dir=None):
    catalog_dir = Path(catalog_dir or CATALOG_DIR)
    path = catalog_dir / ("%s.yaml" % series)
    if not path.exists():
        raise CatalogError("no catalog for Odoo %s" % series)
    data, files = _load_raw(path, set())
    if str(data.get("odoo_version")) != series:
        raise CatalogError("%s: odoo_version must be %s" % (path.name, series))
    rules = [_validate_rule(raw, i) for i, raw in enumerate(data.get("rules") or [])]
    seen = set()
    for rule in rules:
        if rule.rule != "delete" and rule.key in seen:
            raise CatalogError("duplicate rule for %s" % rule.key)
        seen.add(rule.key)
    neutralize = []
    for idx, item in enumerate(data.get("neutralize") or []):
        if not isinstance(item, dict) or set(item) - {"name", "table", "sql"} or not item.get("sql"):
            raise CatalogError("neutralize #%d: needs 'name', 'table' and 'sql'" % idx)
        neutralize.append(item)
    att = data.get("attachments") or {}
    unknown = set(att) - {"delete", "keep"}
    if unknown:
        raise CatalogError("attachments: unknown keys %s" % sorted(unknown))
    sha = hashlib.sha256()
    for f in files:
        sha.update(f.read_bytes())
    return Catalog(
        odoo_version=series,
        rules=rules,
        attachments_delete=_validate_selection(att.get("delete"), "delete"),
        attachments_keep=_validate_selection(att.get("keep"), "keep"),
        neutralize=neutralize,
        login_keep=tuple(data.get("login_keep") or ()),
        vars=dict(data.get("vars") or {}),
        digest=sha.hexdigest()[:12],
    )


def available_series(catalog_dir=None):
    catalog_dir = Path(catalog_dir or CATALOG_DIR)
    return sorted(p.stem for p in catalog_dir.glob("[0-9]*.yaml"))
