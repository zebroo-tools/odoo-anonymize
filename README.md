# odoo-anonymize

Two tools live in this repository:

- `anonymize/` – the old Odoo module. It fills fields with random values by
  field-name pattern and runs only in DEVMODE. Unchanged.
- `odoo_pseudonymize/` – a standalone command line tool. It pseudonymises a
  **temporary copy** of an Odoo database and its filestore for stage systems.
  Nothing is installed in the customer database.

## odoo-pseudonymize

### Install

```bash
uv venv && uv pip install -e '.[dev]'
```

### Docker image

The image holds only the tool, no Postgres programs; it runs as an
unprivileged user. Pass `--user` with the owner of the work directory, so the
copy and the protocol are not owned by root. The base image is pinned by digest
and the Python dependencies come from `requirements.lock` (exported from
`uv.lock`, with hashes).

```bash
docker build -t registry.zebroo.de/odoo-pseudonymize:0.1.0 .
docker push registry.zebroo.de/odoo-pseudonymize:0.1.0      # after the merge
# Mount the common parent of source filestore and work directory: the tool
# hardlinks files from the source into the destination, and hardlinks do not cross
# two bind mounts. It writes only into the work directory.
docker run --rm --user "$(id -u):$(id -g)" --network container:<postgres> \
    -v /data:/data -e PGHOST=127.0.0.1 -e PGUSER=odoo \
    registry.zebroo.de/odoo-pseudonymize:0.1.0 \
    --db stage_copy --confirm-copy stage_copy --protocol /data/work/protocol.json
```

The image is referenced by the shop as `ZCLOUD_PSEUDO_IMAGE`
(`registry.zebroo.de/odoo-pseudonymize:<version>`); the call in the seed passes
`--db <copy> --confirm-copy <copy>`, the source and destination filestore and the
protocol file.

### Run

Run it only on a disposable copy. `--confirm-copy` must repeat the name of the
connected database.

```bash
createdb -T kunde_prod stage_copy        # or restore a dump
odoo-pseudonymize --db stage_copy --confirm-copy stage_copy \
    --src-filestore /data/filestore/kunde_prod \
    --dst-filestore /data/filestore/stage_copy \
    --protocol /var/log/pseudonymize/stage_copy.json
```

Options:

| Option | Meaning |
|---|---|
| `--db` / `--dsn` | target database (PG* environment or libpq string) |
| `--confirm-copy DB` | safety check: name of the copy |
| `--src-filestore` / `--dst-filestore` | source filestore (read only) and a new, empty target filestore |
| `--addons-path` | run the `data/neutralize.sql` of all installed modules instead of the catalog fallback (repeatable) |
| `--catalog-dir` | own field catalogs |
| `--allow-column TABLE.COLUMN` | residual-scan hits in this column do not fail the gate (repeatable) |
| `--protocol` | path of the JSON protocol |

### What it does

1. **Rules** from the field catalog (`odoo_pseudonymize/catalog/<series>.yaml`,
   shared rules in `common.yaml`): delete, keyed pseudonyms, clear, fixed values,
   recompute of dependent fields (display names, commercial company name).
2. **Keyed pseudonyms**: HMAC-SHA256 with a random 32-byte key per run
   (`os.urandom`). The key lives only in memory and is zeroed after the rules.
   Equal values give equal pseudonyms within one run; two runs differ.
   Generators: name, company, e-mail (`@example.invalid`), phone, street,
   zip/city, IBAN (valid check digits, original country), VAT, login
   (`user<id>@example.invalid`).
3. **Attachments**: catalog deletes (e.g. personal images), the positive list
   (assets, product images, company logo, website) is hard-linked into the
   target filestore, everything else gets a PDF/PNG/text placeholder.
4. **Neutralisation** like `odoo neutralize` (mail servers, crons except
   autovacuum, payment providers, webhooks, website, IAP, OAuth …), plus stored
   mail credentials and `web.base.url`.
5. **Gate**: fixed checks (e-mails, logins, mail queue, tracking values,
   attachments, crons, mail servers, bank accounts) and a residual scan of all
   text/jsonb columns for the original e-mails, IBANs and phone numbers.
   E-mail or IBAN hits fail the run; phone hits are warnings.
6. Only after a passed gate the marker `zebroo.pseudonymized` is set in
   `ir_config_parameter`.

The own company (partners of `res_company`) keeps its data.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | done, gate passed, marker set |
| 1 | unexpected error, everything rolled back |
| 2 | precheck failed, nothing changed |
| 3 | gate failed: work committed, **no marker** – do not hand the copy over |

### Protocol

One JSON file per run: run id, versions, catalog digest, row counts per rule,
attachment counters, neutralisation steps, gate checks and residual hits per
table/column. It never contains a value from the database, a pseudonym or the key.

### Catalog

Each rule names `model`, `table` and `field` as in the concept. Rule types:
`pseudo_name`, `pseudo_company`, `pseudo_email`, `pseudo_phone`, `pseudo_street`,
`pseudo_zip_city`, `pseudo_iban`, `pseudo_vat`, `pseudo_login`, `clear`, `fixed`,
`delete`, `recompute`. Version files `extends: common.yaml` and may
`remove_rules` or add rules. Missing tables/columns are logged as
`nicht vorhanden`. Rules beyond the concept carry a `note`.

### Limits

- Free-text names are not scanned by the gate (only e-mails, IBANs, phones).
- The residual scan reads every text column; it takes time on large databases.
- Custom modules may hold personal data the catalog does not know; add rules or
  use `--allow-column` deliberately.

### Tests

```bash
.venv/bin/python -m pytest
```

The integration tests start a throw-away PostgreSQL cluster (`initdb`/`pg_ctl`
on PATH or `PG_BIN`); without them they are skipped.
