# AWS editorial preview

The preview uses Ubuntu 24.04 on Lightsail. Gunicorn listens on loopback behind Nginx and uses PostgreSQL over a local socket. Wagtail uploads live in `/srv/uwc-connect/shared/media` and keep the application's collection and document access checks. The preview sends noindex headers and runs donations in test mode.

## Install on a fresh host

Provision a static IPv4, allow HTTP and HTTPS in Lightsail and restrict SSH to the authorised operator or browser client. Install PostgreSQL, Nginx, Git, curl, Python 3.12 and uv. Create an OS service user and a PostgreSQL login both named `uwcconnect`, using local peer authentication and a database owned by that login. Give the service user a writable home under `/srv/uwc-connect/home`.

Use Certbot 5.4 or newer to provision a publicly trusted IP certificate. Use webroot mode with `/var/www/html`, the `shortlived` profile and an Nginx reload hook for renewals. Enable the Certbot renewal timer. The installer expects the IP certificate in `/etc/letsencrypt/live/<ip>/`.

From a reviewed checkout, run `sudo bash deploy/lightsail/install-preview.sh <static-ipv4>`. The first deployment uses the previously verified public handover commit. The installer generates a server-only Django secret, imports the checksum-pinned release once and leaves the seeded accounts without usable passwords. Set the `owner` password interactively with Django's `changepassword` command under the preview profile. Use individual Wagtail accounts for the editorial team.

## CMS passwords

Give each editor an individual account and a unique initial password. Editors can change it after signing in under Account → Change password. Existing preview hosts enable this with `WAGTAIL_PASSWORD_MANAGEMENT_ENABLED=true` in `/etc/uwc-connect/preview.env`, which Gunicorn reads when it starts. The installer sets it for fresh hosts. For forgotten passwords, a CMS administrator sets a new initial password.

## Continuous delivery

Set the GitHub Actions repository variable `AWS_PREVIEW_URL` to the HTTPS base URL without a trailing slash. Keep reviews and all test jobs on changes to `main`. After a successful main run, GitHub Actions creates `aws-preview-<commit>`. The server checks main and the matching tag every minute and prepares the exact tested revision. The final Actions job verifies the reported revision, PostgreSQL health, both language home pages and the CMS login route.

`sudo journalctl -u uwc-connect-update -u uwc-connect --no-pager -n 100` shows deployment and application status. With no pending migrations, a failed health check switches back to the prior release. Before migrations the updater stops Gunicorn and takes a PostgreSQL dump under `/srv/uwc-connect/backups`. If a migration or its subsequent health check fails, the updater preserves the dump and leaves the service stopped for recovery. Review the logs and use the backup if restoration is required before clearing `migration-failed` and resuming deployment. Keep daily Lightsail snapshots enabled for media and host recovery.
