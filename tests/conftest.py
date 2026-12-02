# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Fixtures: a throw-away PostgreSQL cluster and an Odoo-like test database.

The integration tests need ``initdb`` and ``pg_ctl`` (PATH or ``PG_BIN``).
Without them they are skipped; the unit tests run anyway.
"""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import tempfile
import uuid
from pathlib import Path

import psycopg2
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def _pg_bin(name):
    base = os.environ.get("PG_BIN")
    if base:
        path = Path(base) / name
        return str(path) if path.exists() else None
    return shutil.which(name)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def pg_cluster():
    initdb, pg_ctl = _pg_bin("initdb"), _pg_bin("pg_ctl")
    if not initdb or not pg_ctl:
        pytest.skip("initdb/pg_ctl not found (set PG_BIN)")
    bindir = Path(initdb).resolve().parent
    root = Path(tempfile.mkdtemp(prefix="pz"))
    data, sock = root / "data", root / "s"
    sock.mkdir()
    port = _free_port()
    subprocess.run(
        [initdb, "-D", str(data), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-locale"],
        check=True, capture_output=True,
    )
    subprocess.run(
        [pg_ctl, "-D", str(data), "-l", str(root / "log"), "-w", "-o",
         "-p %d -k %s -c listen_addresses=''" % (port, sock), "start"],
        check=True, capture_output=True,
    )
    try:
        yield {"host": str(sock), "port": port, "user": "postgres", "bindir": bindir}
    finally:
        subprocess.run([pg_ctl, "-D", str(data), "-m", "immediate", "stop"], capture_output=True)
        shutil.rmtree(root, ignore_errors=True)


def dsn(cluster, dbname):
    return "host=%s port=%d user=%s dbname=%s" % (cluster["host"], cluster["port"], cluster["user"], dbname)


def _write_file(filestore, content):
    checksum = hashlib.sha1(content).hexdigest()
    fname = "%s/%s" % (checksum[:2], checksum)
    path = filestore / fname
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return checksum, fname


# name -> (res_model, res_field, res_id, mimetype, content, in filestore?)
ATTACHMENTS = {
    "erika.png": ("res.partner", "image_1920", 3, "image/png", b"PNG-ERIKA", True),
    "logo.png": ("res.partner", "image_1920", 1, "image/png", b"PNG-LOGO", True),
    "stuhl.png": ("product.template", "image_1920", 1, "image/png", b"PNG-STUHL", True),
    "rechnung.pdf": ("account.move", None, 1, "application/pdf", b"%PDF erika@kunde-ag.de", True),
    "scan.png": ("sale.order", None, 1, "image/png", b"PNG-SCAN", False),
    "notiz.txt": ("res.partner", None, 3, "text/plain", b"Notiz zu Erika", True),
}


class OdooDb:
    def __init__(self, cluster, name, src_filestore):
        self.cluster = cluster
        self.name = name
        self.dsn = dsn(cluster, name)
        self.src_filestore = src_filestore

    def query(self, sql, params=None):
        conn = psycopg2.connect(self.dsn)
        try:
            with conn.cursor() as cr:
                cr.execute(sql, params)
                rows = cr.fetchall() if cr.description else None
            conn.commit()
            return rows
        finally:
            conn.close()

    def value(self, sql, params=None):
        return self.query(sql, params)[0][0]

    def dump(self):
        out = subprocess.run(
            [str(self.cluster["bindir"] / "pg_dump"), "--no-owner", self.dsn],
            check=True, capture_output=True,
        )
        return out.stdout


@pytest.fixture
def make_db(pg_cluster, tmp_path):
    """Factory: create a fresh test database with its source filestore."""
    created = []

    def factory(sql_file="odoo19.sql"):
        name = "pz_%s" % uuid.uuid4().hex[:10]
        admin = psycopg2.connect(dsn(pg_cluster, "postgres"))
        admin.autocommit = True
        with admin.cursor() as cr:
            cr.execute('CREATE DATABASE "%s"' % name)
        admin.close()
        created.append(name)
        src = tmp_path / ("src-" + name)
        src.mkdir()
        db = OdooDb(pg_cluster, name, src)
        conn = psycopg2.connect(db.dsn)
        with conn.cursor() as cr:
            cr.execute((FIXTURES / sql_file).read_text(encoding="utf-8"))
            for fname_, (model, field, res_id, mimetype, content, on_disk) in ATTACHMENTS.items():
                checksum = hashlib.sha1(content).hexdigest()
                store = None
                if on_disk:
                    checksum, store = _write_file(src, content)
                cr.execute(
                    "INSERT INTO ir_attachment (name, res_model, res_field, res_id, store_fname, db_datas, "
                    "checksum, file_size, mimetype, index_content, description) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (fname_, model, field, res_id, store, None if on_disk else psycopg2.Binary(content),
                     checksum, len(content), mimetype,
                     "Index erika@kunde-ag.de" if fname_ in ("rechnung.pdf", "notiz.txt") else None,
                     "Beschreibung"),
                )
            cr.execute(
                "INSERT INTO ir_attachment (name, res_model, type, url, public) "
                "VALUES ('web.assets_backend.min.js', 'ir.ui.view', 'url', '/web/assets/1/web.assets_backend.min.js', true)"
            )
        conn.commit()
        conn.close()
        return db

    yield factory
    admin = psycopg2.connect(dsn(pg_cluster, "postgres"))
    admin.autocommit = True
    with admin.cursor() as cr:
        for name in created:
            cr.execute('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name)
    admin.close()


@pytest.fixture
def run_cli(tmp_path, capsys):
    """Run the command line in-process; return (exit code, protocol, output)."""
    from odoo_pseudonymize import cli

    def runner(db, *extra, confirm=None, protocol_name="protocol.json"):
        path = tmp_path / protocol_name
        argv = ["--dsn", db.dsn, "--confirm-copy", confirm or db.name, "--protocol", str(path), *extra]
        code = cli.main(argv)
        captured = capsys.readouterr()
        protocol = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        return code, protocol, captured.out + captured.err

    return runner
