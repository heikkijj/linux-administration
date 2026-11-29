# Week 5: local LLM chat

The [chat](http://193.166.24.18/viikko5/) runs on Server A with
Flask, Gunicorn, Ollama and MariaDB. The
[documentation](http://193.166.24.18/viikko5/ohjeet/) records the
architecture, security limitations and verification results.

## Local checks

Use Python 3.12 and create a virtual environment, then:

```sh
python -m pip install -r viikko5-app/requirements.txt
python -m ruff check --select E9,F63,F7,F82 viikko5-app
python -m pytest -q viikko5-app/test_app.py
```

Tests mock the database and model; neither is needed locally.

## Server setup

Install MariaDB, Python venv support, Nginx and Ollama, and pull
`qwen2.5:0.5b`. Create the non-login user and group `viikko5`, the database
`viikko5_chat`, and `viikko5_app@localhost` with SELECT and INSERT on that
database only. An administrator creates the table using `schema.sql`.

Create `/etc/viikko5/app.env`, owned by `root:viikko5` with mode 640,
containing `DB_PASSWORD`, `FLASK_SECRET` and `OLLAMA_MODEL`; the parent
directory has mode 750. Do not commit the file or its values. Create
`/opt/viikko5/releases` for the deployment account. Configure Ollama and
Gunicorn to listen on loopback.

For a **fresh** installation, after checking that these names and paths do
not already exist, an administrator can use the following on the server
from the repository root. Keep the same shell open for the database setup.
Stop on any error and inspect the partially created resources before retrying.

```sh
sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin viikko5
sudo install -d -o root -g viikko5 -m 750 /etc/viikko5
DB_PASSWORD=$(openssl rand -hex 32)
FLASK_SECRET=$(openssl rand -hex 32)
sudo install -o root -g viikko5 -m 640 /dev/null /etc/viikko5/app.env
{
  printf 'DB_PASSWORD=%s\n' "$DB_PASSWORD"
  printf 'FLASK_SECRET=%s\n' "$FLASK_SECRET"
  printf '%s\n' 'OLLAMA_MODEL=qwen2.5:0.5b'
} | sudo tee /etc/viikko5/app.env >/dev/null
sudo mariadb < viikko5-app/schema.sql
sudo mariadb <<SQL
CREATE USER 'viikko5_app'@'localhost' IDENTIFIED BY '${DB_PASSWORD}';
GRANT SELECT, INSERT ON viikko5_chat.* TO 'viikko5_app'@'localhost';
SQL
unset DB_PASSWORD FLASK_SECRET
sudo install -d -o ubuntu -g ubuntu -m 755 /opt/viikko5 /opt/viikko5/releases
```

`schema.sql` creates the database and table; do not rerun it on an existing
deployment. The database password above is generated locally and must match
the one stored in `app.env`. Review the deployment account if it is not
`ubuntu`. The deploy script creates `release.env` with the commit SHA.

Add `include /etc/nginx/snippets/viikko5.conf;` inside the existing site's
server block, without replacing the site. Create an empty snippet first,
test with `sudo nginx -t`, and reload only on success. A deployment installs
the snippet and `viikko5.service` from `deploy/`.

Configure GitHub Actions repository secrets `CPOUTA_HOST`, `CPOUTA_USER`,
`CPOUTA_SSH_KEY` and `CPOUTA_KNOWN_HOSTS`. Use a separate deployment key
and verify the SSH host key through a trusted connection. Allow runner SSH
access through the firewall and understand the risk: the example uses the
`ubuntu` account with passwordless sudo. Restrict MariaDB network access.

Pushes and pull requests run the linter and tests. A successful push to
`main` creates a release, tests and reloads Nginx, restarts the Week 5
service and verifies `/viikko5/health` against the deployed SHA. Deployments
use a finite concurrency queue; for this exercise, wait for each deployment
to finish before pushing the next. Failed tests do not deploy.

The site currently uses HTTP, not HTTPS: neither chat contents nor session
cookies are protected in transit. Do not submit confidential information.
