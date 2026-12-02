# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
import copy
import pickle

import pytest

from odoo_pseudonymize import keyed
from odoo_pseudonymize.keyed import KEY_BYTES, KeyedHasher, normalize


def test_normalize_variants():
    assert normalize("email", "  Erika@Kunde-AG.de ") == "erika@kunde-ag.de"
    assert normalize("phone", "+49 (171) 123-4567") == "491711234567"
    assert normalize("iban", "de44 5001 0517") == "de4450010517"
    assert normalize("name", None) == ""


def test_same_value_same_digest_within_run():
    hasher = KeyedHasher()
    assert hasher.digest("name", "Erika Mustermann") == hasher.digest("name", "erika  mustermann")
    assert hasher.digest("name", "Erika") != hasher.digest("email", "Erika")


def test_two_runs_differ():
    assert KeyedHasher().digest("name", "Erika") != KeyedHasher().digest("name", "Erika")


def test_key_from_urandom_and_zeroed_on_discard(monkeypatch):
    calls = []

    def fake_urandom(n):
        calls.append(n)
        return bytes(range(1, n + 1))

    monkeypatch.setattr(keyed.os, "urandom", fake_urandom)
    hasher = KeyedHasher()
    assert calls == [KEY_BYTES] and KEY_BYTES == 32
    hasher.discard()
    assert bytes(hasher._key) == bytes(KEY_BYTES)
    with pytest.raises(RuntimeError):
        hasher.digest("name", "x")


def test_key_not_exposed():
    hasher = KeyedHasher()
    key = bytes(hasher._key)
    assert key.hex() not in repr(hasher) and key.hex() not in str(hasher)
    for func in (pickle.dumps, copy.copy, copy.deepcopy):
        with pytest.raises(TypeError):
            func(hasher)
    with pytest.raises(AttributeError):
        hasher.__dict__  # noqa: B018 - no dict that could leak into a dump


def test_context_manager_discards():
    with KeyedHasher() as hasher:
        hasher.digest("name", "x")
    assert hasher.discarded
