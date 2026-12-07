# Part of Zebroo GmbH. See LICENSE file for full copyright and licensing details (www.zebroo.de/license).
# Image of the odoo-pseudonymize command line tool. It needs no Postgres
# binaries: the tool talks to the database through psycopg2 only.
#
#   docker build -t registry.zebroo.de/odoo-pseudonymize:<version> .
#   docker run --rm --user "$(id -u):$(id -g)" --network container:<pg> \
#       -v /data:/data -e PGHOST=127.0.0.1 -e PGUSER=odoo \
#       registry.zebroo.de/odoo-pseudonymize:<version> --db copy --confirm-copy copy ...
#
# The base image is pinned by digest and the Python dependencies come from
# requirements.lock (exported from uv.lock, with hashes): a rebuild pulls neither
# another base image nor other package versions than the ones that were tested.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /src
COPY pyproject.toml requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY odoo_pseudonymize ./odoo_pseudonymize
RUN pip install --no-cache-dir --no-deps . && rm -rf /src

# Run as an unprivileged user by default. Callers should pass --user with the
# owner of the work directory, so the copy and the protocol are not root-owned.
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["odoo-pseudonymize"]
CMD ["--help"]
