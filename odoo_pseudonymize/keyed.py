# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Keyed hashing with a per-run random key.

The key lives only in this object: it is created from ``os.urandom``, never
written to a file, the database, the environment, the command line or a log,
and it is overwritten with zeros by :meth:`KeyedHasher.discard`.

Limit: CPython and OpenSSL may keep transient internal copies of the key
(HMAC pads) in freed memory. The process ends right after the run, which
releases that memory as well.
"""

import hashlib
import hmac
import os
import re
import unicodedata

KEY_BYTES = 32

_WS = re.compile(r"\s+")
_NON_DIGIT = re.compile(r"\D")


def normalize(kind, value):
    """Normalise a clear value so that trivial spelling variants match."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = _WS.sub(" ", text).strip().lower()
    if kind == "iban":
        return text.replace(" ", "")
    if kind == "phone":
        return _NON_DIGIT.sub("", text)
    return text


class KeyedHasher:
    """HMAC-SHA256 over ``kind + ":" + normalize(value)`` with a random key."""

    __slots__ = ("_key", "_discarded")

    def __init__(self):
        self._key = bytearray(os.urandom(KEY_BYTES))
        self._discarded = False

    def digest(self, kind, value):
        if self._discarded:
            raise RuntimeError("key already discarded")
        msg = f"{kind}:{normalize(kind, value)}".encode("utf-8")
        return hmac.new(self._key, msg, hashlib.sha256).digest()

    def discard(self):
        """Overwrite the key buffer. The hasher is unusable afterwards."""
        for i in range(len(self._key)):
            self._key[i] = 0
        self._discarded = True

    @property
    def discarded(self):
        return self._discarded

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.discard()
        return False

    def __repr__(self):
        return "<KeyedHasher discarded=%s>" % self._discarded

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("KeyedHasher must not be pickled or copied")

    def __copy__(self):
        raise TypeError("KeyedHasher must not be pickled or copied")

    def __deepcopy__(self, memo):
        raise TypeError("KeyedHasher must not be pickled or copied")
