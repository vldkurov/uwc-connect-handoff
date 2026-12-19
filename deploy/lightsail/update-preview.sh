#!/usr/bin/env bash
set -euo pipefail

root=/srv/uwc-connect
repository=https://github.com/vldkurov/uwc-connect-handoff.git
mirror="$root/repository.git"
approved_bootstrap=9d3d3cf29d34279eda13ea2f39e207daaf5b9308

exec 9>"$root/deploy.lock"
flock -n 9 || exit 0

if [[ ! -d "$mirror" ]]; then
    git init --bare "$mirror"
fi

git -C "$mirror" fetch --no-tags "$repository" refs/heads/main
revision=$(git -C "$mirror" rev-parse FETCH_HEAD)
if [[ "${1:-}" == "--bootstrap" && ! -e "$root/current" ]]; then
    # The handover revision was verified before the AWS workflow existed.
    revision="$approved_bootstrap"
else
    marker=$(git ls-remote --refs "$repository" "refs/tags/aws-preview-$revision")
    if [[ "${marker%%$'\t'*}" != "$revision" ]]; then
        echo "Waiting for the required CI jobs for $revision."
        exit 0
    fi
fi

previous=$(readlink "$root/current" || true)
release="$root/releases/$revision"
if [[ "$previous" == "$release" && -f "$root/active-revision" ]] &&
    [[ "$(cat "$root/active-revision")" == "$revision" ]]; then
    exit 0
fi

if [[ -n "$previous" ]]; then
    git -C "$mirror" merge-base --is-ancestor "${previous##*/}" "$revision"
fi
if [[ -e "$root/migration-failed" ]]; then
    echo "Resolve the interrupted migration before deploying another revision." >&2
    exit 1
fi

as_app() {
    runuser -u uwcconnect -- "$@"
}

manage() {
    as_app env PYTHONPATH=/etc/uwc-connect DJANGO_SETTINGS_MODULE=preview_settings \
        "$release/.venv/bin/python" "$release/manage.py" "$@"
}

activate() {
    ln -sfn "$1" "$root/current.next"
    mv -Tf "$root/current.next" "$root/current"
}

check_web() {
    local path
    for path in /health/ /en/ /uk/ /cms/login/; do
        curl --retry 8 --retry-delay 1 --retry-all-errors --max-time 5 -fsS \
            -H "Host: $ALLOWED_HOSTS" -H 'X-Forwarded-Proto: https' \
            "http://127.0.0.1:8000$path" -o /dev/null || return
    done
}

set -a
source /etc/uwc-connect/preview.env
set +a

if [[ "$previous" != "$release" ]]; then
    install -d -o uwcconnect -g uwcconnect "$release"
    git -C "$mirror" archive "$revision" | as_app tar -xf - -C "$release"
    as_app /usr/local/bin/uv sync --directory "$release" --locked --no-dev --python /usr/bin/python3.12
    manage collectstatic --noinput
fi

schema_changes=false
if ! manage migrate --check; then
    schema_changes=true
    systemctl stop uwc-connect.service
    rm -f "$root/active-revision"
    touch "$root/migration-failed"
    backup="$root/backups/pre-${revision}-$(date -u +%Y%m%dT%H%M%S).dump"
    if ! as_app pg_dump --format=custom uwcconnect > "$backup"; then
        rm -f "$backup" "$root/migration-failed"
        if [[ -n "$previous" ]]; then
            systemctl start uwc-connect.service
        fi
        exit 1
    fi
    chmod 0600 "$backup"
    manage migrate --noinput
fi

if [[ -z "$previous" ]]; then
    manage shell < /etc/uwc-connect/seed_preview.py
fi

rm -f "$root/active-revision"
activate "$release"
if systemctl restart uwc-connect.service && check_web; then
    printf '%s\n' "$revision" > "$root/active-revision.next"
    mv -f "$root/active-revision.next" "$root/active-revision"
    rm -f "$root/migration-failed"
    echo "AWS preview is serving $revision."
else
    systemctl stop uwc-connect.service
    if [[ -n "$previous" && "$schema_changes" == false ]]; then
        activate "$previous"
        systemctl start uwc-connect.service
        if check_web; then
            printf '%s\n' "${previous##*/}" > "$root/active-revision"
        fi
    fi
    exit 1
fi
