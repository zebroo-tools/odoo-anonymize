# Changelog-Fragmente

Je Änderung eine Datei `changelog.d/<Ticket>.<Typ>.md`, z. B. `ZO-06767.added.md`.
Typen: `security`, `added`, `changed`, `fixed`, `removed`.

Aus Sicht der Testerin schreiben: was aufrufen, worauf achten. Beispiel:

```
Neues Kommando `odoo-pseudonymize`: pseudonymisiert eine Kopie der Datenbank.
Nach dem Lauf im JSON-Protokoll prüfen, dass `result` auf `ok` steht.
```

Beim Release: `towncrier build --version <x.y.z>` als eigener Commit.
