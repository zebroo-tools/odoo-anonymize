# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
"""Generators: turn an HMAC digest of a clear value into a pseudonym.

Every generator is deterministic for a given hasher (key) and input, so the
same clear value gets the same pseudonym everywhere within one run.
"""

import re
import unicodedata

from .wordlists import COMPANY_WORDS, FIRST_NAMES, LAST_NAMES, STREETS, ZIP_CITIES

PSEUDO_DOMAIN = "example.invalid"

# Domains reserved for documentation and testing (RFC 2606, RFC 6761). No
# person can own an address there; Odoo uses them for demo data and quotes
# them in its shipped mail templates.
RESERVED_DOMAINS = ("example.com", "example.net", "example.org")
RESERVED_TLDS = ("example", "invalid", "test", "localhost")

# ISO 13616 IBAN lengths per country (subset that covers SEPA and neighbours).
IBAN_LENGTHS = {
    "AD": 24, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24,
    "DE": 22, "DK": 18, "EE": 20, "ES": 24, "FI": 18, "FR": 27, "GB": 22,
    "GI": 23, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IS": 26, "IT": 27,
    "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18,
    "NO": 15, "PL": 28, "PT": 25, "RO": 24, "SE": 24, "SI": 19, "SK": 24,
    "SM": 27, "VA": 22,
}

IBAN_RE = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$")
EMAIL_RE = re.compile(r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)


def is_reserved_email(address):
    """True if the address belongs to a reserved documentation/test domain."""
    domain = address.rsplit("@", 1)[-1].lower().rstrip(".")
    if domain.rsplit(".", 1)[-1] in RESERVED_TLDS:
        return True
    return any(domain == d or domain.endswith("." + d) for d in RESERVED_DOMAINS)


def _pick(seq, digest, start):
    return seq[int.from_bytes(digest[start:start + 4], "big") % len(seq)]


def _digits(digest, count):
    """``count`` decimal digits derived from the digest (count <= 70)."""
    return str(int.from_bytes(digest, "big")).zfill(78)[-count:]


def slug(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = text.replace("ß", "ss")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-zA-Z0-9]+", ".", text).strip(".").lower()
    return text or "kontakt"


def iban_checksum(country, bban):
    """Two check digits per ISO 7064 mod 97-10."""
    rearranged = bban + country + "00"
    numeric = "".join(str(int(c, 36)) for c in rearranged)
    return "%02d" % (98 - int(numeric) % 97)


def iban_is_valid(iban):
    iban = iban.replace(" ", "").upper()
    if not IBAN_RE.match(iban):
        return False
    rearranged = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1


def looks_like_iban(value):
    return bool(IBAN_RE.match(re.sub(r"\s+", "", value or "").upper()))


def pseudo_name(hasher, value, **_ctx):
    digest = hasher.digest("name", value)
    return "%s %s" % (_pick(FIRST_NAMES, digest, 0), _pick(LAST_NAMES, digest, 4))


def pseudo_company(hasher, value, **_ctx):
    digest = hasher.digest("company", value)
    return "Firma %s %s GmbH" % (_pick(COMPANY_WORDS, digest, 0), digest[8:10].hex().upper())


def pseudo_email(hasher, value, name=None, **_ctx):
    """``<name slug>.<hex>@example.invalid``.

    ``name`` is the pseudonym of the name that belongs to this address (see
    the ``name_from`` option); without it, the name part comes from the
    address itself.
    """
    digest = hasher.digest("email", value)
    if not name:
        name = "%s %s" % (_pick(FIRST_NAMES, digest, 0), _pick(LAST_NAMES, digest, 4))
    return "%s.%s@%s" % (slug(name), digest[10:12].hex(), PSEUDO_DOMAIN)


def pseudo_phone(hasher, value, **_ctx):
    digest = hasher.digest("phone", value)
    return "+49 30 %s" % _digits(digest, 8)


def pseudo_street(hasher, value, **_ctx):
    digest = hasher.digest("street", value)
    return "%s %d" % (_pick(STREETS, digest, 0), 1 + int.from_bytes(digest[4:6], "big") % 199)


def pseudo_zip_city(hasher, zip_value, city_value):
    """Return a matching (zip, city) pair."""
    digest = hasher.digest("zip_city", "%s|%s" % (zip_value or "", city_value or ""))
    return _pick(ZIP_CITIES, digest, 0)


def pseudo_iban(hasher, value, **_ctx):
    """IBAN with the original country code and valid mod-97 check digits.

    A value that is not an IBAN (plain account number) becomes digits of the
    same length.
    """
    compact = re.sub(r"\s+", "", value or "").upper()
    digest = hasher.digest("iban", compact)
    if IBAN_RE.match(compact):
        country = compact[:2]
        length = IBAN_LENGTHS.get(country, len(compact))
        bban = _digits(digest, length - 4)
        return country + iban_checksum(country, bban) + bban
    count = len(re.sub(r"[^A-Z0-9]", "", compact)) or 10
    return _digits(digest, min(count, 70))


def pseudo_vat(hasher, value, **_ctx):
    """Country prefix of the original plus digits from the HMAC."""
    compact = re.sub(r"\s+", "", value or "")
    digest = hasher.digest("vat", compact)
    match = re.match(r"^([A-Za-z]{2})", compact)
    prefix = match.group(1).upper() if match else ""
    count = len(re.sub(r"\D", "", compact)) or 9
    return prefix + _digits(digest, min(count, 20))


def pseudo_login(hasher, value, row_id=None, keep=(), **_ctx):
    """``user<id>@example.invalid``; the record id keeps logins unique."""
    if value in keep:
        return value
    return "user%d@%s" % (row_id, PSEUDO_DOMAIN)


# rule name -> (generator, needle kind for the residual-data scan)
GENERATORS = {
    "pseudo_name": (pseudo_name, None),
    "pseudo_company": (pseudo_company, None),
    "pseudo_email": (pseudo_email, "email"),
    "pseudo_phone": (pseudo_phone, "phone"),
    "pseudo_street": (pseudo_street, None),
    "pseudo_iban": (pseudo_iban, "iban"),
    "pseudo_vat": (pseudo_vat, None),
    "pseudo_login": (pseudo_login, "email"),
}
