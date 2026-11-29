#!/usr/bin/env bash
set -euo pipefail

sha=${1:?Anna commit-SHA}
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "Virheellinen SHA" >&2; exit 1; }
release="/opt/viikko5/releases/$sha"
test -f "$release/app.py"
test -f "$release/deploy/nginx.conf"
test -f "$release/deploy/viikko5.service"

python3 -m venv "$release/.venv"
"$release/.venv/bin/python" -m pip install -r "$release/requirements.txt"
chmod -R a+rX "$release"
sudo install -m 644 "$release/deploy/viikko5.service" /etc/systemd/system/viikko5.service

backup=$(mktemp)
sudo cp /etc/nginx/snippets/viikko5.conf "$backup"
sudo install -m 644 "$release/deploy/nginx.conf" /etc/nginx/snippets/viikko5.conf
if ! sudo nginx -t; then
    sudo install -m 644 "$backup" /etc/nginx/snippets/viikko5.conf
    rm -f "$backup"
    echo "Nginx-testin virhe: palautettiin aiempi snippet." >&2
    exit 1
fi
rm -f "$backup"

printf 'APP_COMMIT=%s\n' "$sha" | sudo tee /etc/viikko5/release.env >/dev/null
sudo chown root:viikko5 /etc/viikko5/release.env
sudo chmod 640 /etc/viikko5/release.env
ln -sfn "$release" /opt/viikko5/current
sudo systemctl daemon-reload
sudo systemctl enable viikko5.service
sudo systemctl reload nginx
sudo systemctl restart viikko5.service
sudo systemctl is-active --quiet viikko5.service

for attempt in $(seq 1 30); do
    if curl -fsS http://127.0.0.1/viikko5/health |
        python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["sha"] == sys.argv[1] else 1)' "$sha"; then
        echo "Julkaistu ja tarkistettu: $sha"
        exit 0
    fi
    sleep 2
done
echo "Virhe: palvelu ei vastaa odotetulla SHA:lla" >&2
exit 1
