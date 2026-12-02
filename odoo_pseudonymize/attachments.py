# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Attachments and filestore.

The catalog lists the attachments to keep (positive list). Kept files are
hard-linked from the source filestore into a new target filestore. All other
binary attachments get a small placeholder file; nothing else of the source
filestore reaches the target.
"""

import hashlib
import os
import shutil
import zlib
from pathlib import Path

import psycopg2

PLACEHOLDER_TEXT = "Platzhalter - pseudonymisierte Stage"


def _pdf_bytes():
    """A minimal one-page PDF with the placeholder text."""
    stream = ("BT /F1 18 Tf 72 720 Td (%s) Tj ET" % PLACEHOLDER_TEXT).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % num + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def _png_bytes():
    """A 1x1 grey PNG."""

    def chunk(kind, data):
        body = kind + data
        return len(data).to_bytes(4, "big") + body + zlib.crc32(body).to_bytes(4, "big")

    ihdr = (1).to_bytes(4, "big") + (1).to_bytes(4, "big") + bytes([8, 0, 0, 0, 0])
    idat = zlib.compress(b"\x00\xc0")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


# group -> (mimetype, extension, content); the SQL condition picks the group
PLACEHOLDERS = {
    "pdf": ("application/pdf", "pdf", _pdf_bytes(), "mimetype = 'application/pdf'"),
    "image": ("image/png", "png", _png_bytes(), "mimetype LIKE 'image/%%'"),
    "other": ("text/plain", "txt", (PLACEHOLDER_TEXT + "\n").encode("utf-8"), "TRUE"),
}


def placeholder_checksums():
    return [hashlib.sha1(content).hexdigest() for _m, _e, content, _c in PLACEHOLDERS.values()]


def keep_condition(catalog):
    """SQL condition of the positive list; never NULL.

    Each entry is wrapped in COALESCE: a NULL column (e.g. ``url`` of a
    binary row) would otherwise make ``NOT keep`` NULL and silently skip
    the row in the replacement and in the gate check.
    """
    if not catalog.attachments_keep:
        return "FALSE"
    return "(%s)" % " OR ".join("COALESCE((%s), FALSE)" % item["where"] for item in catalog.attachments_keep)


def _store(dst, content):
    checksum = hashlib.sha1(content).hexdigest()
    fname = "%s/%s" % (checksum[:2], checksum)
    if dst:
        path = Path(dst) / fname
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(content)
    return checksum, fname


def _link(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def process(cr, catalog, protocol, src_filestore=None, dst_filestore=None):
    """Delete, keep and replace attachments; return the counters."""
    stats = {"deleted": 0, "kept": 0, "kept_missing_files": 0, "replaced": 0, "bytes_target": 0}
    for item in catalog.attachments_delete:
        cr.execute("DELETE FROM ir_attachment WHERE type = 'binary' AND (%s)" % item["where"])
        stats["deleted"] += cr.rowcount

    keep = keep_condition(catalog)

    # Keep: hard-link the files of the positive list into the target filestore.
    cr.execute(
        "SELECT DISTINCT store_fname FROM ir_attachment "
        "WHERE type = 'binary' AND store_fname IS NOT NULL AND %s" % keep
    )
    fnames = [row[0] for row in cr.fetchall()]
    cr.execute("SELECT count(*) FROM ir_attachment WHERE type = 'binary' AND %s" % keep)
    stats["kept"] = cr.fetchone()[0]
    if dst_filestore:
        for fname in fnames:
            src = Path(src_filestore) / fname if src_filestore else None
            if not src or not src.is_file() or ".." in Path(fname).parts:
                stats["kept_missing_files"] += 1
                continue
            target = Path(dst_filestore) / fname
            _link(src, target)
            stats["bytes_target"] += target.stat().st_size

    # Replace: everything else with a placeholder per mime group.
    for group, (mimetype, ext, content, cond) in PLACEHOLDERS.items():
        checksum, fname = _store(dst_filestore, content)
        cr.execute(
            """
            UPDATE ir_attachment
               SET store_fname = CASE WHEN db_datas IS NULL THEN %%(fname)s END,
                   db_datas = CASE WHEN db_datas IS NOT NULL THEN %%(data)s END,
                   checksum = %%(checksum)s,
                   file_size = %%(size)s,
                   mimetype = %%(mimetype)s,
                   name = 'anhang-' || id || '.' || %%(ext)s,
                   index_content = NULL,
                   description = NULL
             WHERE type = 'binary'
               AND NOT %s
               AND (checksum IS NULL OR NOT checksum = ANY(%%(placeholders)s))
               AND (%s)
            """ % (keep.replace("%", "%%"), cond),
            {
                "fname": fname,
                "data": psycopg2.Binary(content),
                "checksum": checksum,
                "size": len(content),
                "mimetype": mimetype,
                "ext": ext,
                "placeholders": placeholder_checksums(),
            },
        )
        stats["replaced"] += cr.rowcount
        if dst_filestore:
            stats["bytes_target"] += len(content)

    # Text fields of the remaining non-kept attachments (e.g. type 'url').
    cr.execute(
        "UPDATE ir_attachment SET index_content = NULL, description = NULL "
        "WHERE NOT %s AND (index_content IS NOT NULL OR description IS NOT NULL)" % keep
    )
    protocol.data["attachments"] = stats
    return stats


def check_target_dir(path):
    """The target filestore must be new or empty, so nothing old slips in."""
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise ValueError("target filestore is not empty")
