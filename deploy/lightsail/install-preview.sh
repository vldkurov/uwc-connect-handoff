#!/usr/bin/env bash
set -euo pipefail

public_ip=${1:?Pass the Lightsail static IPv4 address}
[[ "$public_ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
ops=$(cd -- "$(dirname -- "$0")" && pwd)
root=/srv/uwc-connect
settings=/etc/uwc-connect
certificate="/etc/letsencrypt/live/$public_ip"

test -x /usr/local/bin/uv
test -s "$certificate/fullchain.pem"
test -s "$certificate/privkey.pem"
runuser -u uwcconnect -- psql --dbname=uwcconnect -v ON_ERROR_STOP=1 -Atc 'SELECT 1'

install -d -m 0755 "$settings" "$root/releases" "$root/shared"
install -d -m 0700 "$root/backups"
install -d -o uwcconnect -g uwcconnect -m 0750 "$root/shared/media"
if [[ ! -e "$settings/preview.env" ]]; then
    install -m 0640 -g uwcconnect /dev/null "$settings/preview.env"
    {
        printf 'SECRET_KEY=%s\n' "$(openssl rand -hex 48)"
        printf 'ALLOWED_HOSTS=%s\n' "$public_ip"
        printf 'CSRF_TRUSTED_ORIGINS=https://%s\n' "$public_ip"
        printf 'WAGTAILADMIN_BASE_URL=https://%s\n' "$public_ip"
        printf 'DATABASE_URL=postgresql:///uwcconnect?host=/var/run/postgresql\n'
        printf 'WAGTAIL_PASSWORD_MANAGEMENT_ENABLED=true\n'
    } > "$settings/preview.env"
fi

install -m 0644 "$ops/preview_settings.py" "$ops/seed_preview.py" "$settings/"
install -m 0755 "$ops/update-preview.sh" /usr/local/sbin/uwc-connect-update
install -m 0644 "$ops/"*.service "$ops/"*.timer /etc/systemd/system/
systemctl daemon-reload

if [[ ! -e "$root/current" && ! -f "$root/shared/legacy-content.json" ]]; then
    staging=$(mktemp -d)
    trap 'rm -rf "$staging"' EXIT
    install -d -o uwcconnect -g uwcconnect "$staging" "$staging/scripts"
    # The downloader validates the published release asset checksums and the archive paths.
    install -m 0644 "$ops/../../scripts/prepare_demo_assets.py" "$staging/scripts/"
    runuser -u uwcconnect -- env RENDER=true /usr/bin/python3.12 "$staging/scripts/prepare_demo_assets.py"
    cp -a --update=none "$staging/media/." "$root/shared/media/"
    chown -R uwcconnect:uwcconnect "$root/shared/media"
    install -m 0644 "$staging/assets/legacy-content.json" "$root/shared/legacy-content.json"
fi

cat > /etc/nginx/sites-available/uwc-connect <<EOF
server {
    listen 80 default_server;
    server_name $public_ip;

    location ^~ /.well-known/acme-challenge/ {
        root /var/www/html;
        try_files \$uri =404;
    }

    location / {
        return 308 https://$public_ip\$request_uri;
    }
}

server {
    listen 443 ssl default_server;
    server_name $public_ip;
    ssl_certificate $certificate/fullchain.pem;
    ssl_certificate_key $certificate/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 25m;

    location = /deployment-revision {
        alias $root/active-revision;
        default_type text/plain;
        add_header Cache-Control "no-store";
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For \$remote_addr;
    }
}
EOF

if [[ "$(readlink /etc/nginx/sites-enabled/default || true)" == /etc/nginx/sites-available/default ]]; then
    unlink /etc/nginx/sites-enabled/default
fi
ln -sfn /etc/nginx/sites-available/uwc-connect /etc/nginx/sites-enabled/uwc-connect
nginx -t
systemctl reload nginx
/usr/local/sbin/uwc-connect-update --bootstrap
systemctl enable uwc-connect.service
systemctl enable --now uwc-connect-update.timer uwc-connect-scheduled.timer
