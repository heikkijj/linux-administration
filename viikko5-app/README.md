# Week 5: LLM chat and CI/CD

This project runs a web chat on cPouta Server A. A local Ollama model answers
messages, and MariaDB stores each browser session's conversation.

- [Open the chat](http://193.166.24.18/viikko5/)
- [Project documentation and test results](http://193.166.24.18/viikko5/ohjeet/)
- [GitHub Actions runs](https://github.com/heikkijj/linux-administration/actions)
- [Running commit SHA](http://193.166.24.18/viikko5/health)

The request path is browser → Nginx → Flask/Gunicorn → Ollama and MariaDB.
Nginx serves the existing portfolio and forwards `/viikko5/` to Gunicorn on
`127.0.0.1:18085`. Ollama listens on `127.0.0.1:11434`; neither is exposed
directly to the internet. The model is `qwen2.5:0.5b`.

## CI and deployment

GitHub Actions runs Ruff and pytest for every push and pull request. The
tests mock the model and database. For a push to `main`, deployment starts
only after the tests pass:

1. Copy the tested revision to a server release directory and install its
   Python dependencies.
2. Install the repository's systemd unit and Nginx snippet, and test the
   Nginx configuration before reloading it.
3. Restart `viikko5.service` and verify that both the local and public health
   endpoints report the deployed commit SHA.

The [deliberately failing test run](https://github.com/heikkijj/linux-administration/actions/runs/46273456395)
shows that a failed test skips deployment. Deployments use a finite
concurrency queue; wait for each deployment to finish before pushing the next.
The deployment does not restart the existing portfolio service.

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
deployment. The database password is generated on the server and must match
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

## Security

The application runs as the non-login `viikko5` user, with only SELECT and
INSERT privileges for its database account. Credentials stay in the
root-owned environment file and GitHub Actions secrets, not in this repository.
SSH is open to IPv4 addresses for GitHub-hosted runners; the deployment key
uses the `ubuntu` account, which has passwordless sudo. Restrict access where
practical and protect the key and GitHub account.

The site currently uses HTTP, not HTTPS: neither chat contents nor session
cookies are protected in transit. Do not submit confidential information.
