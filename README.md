# UWC Connect

A bilingual website and editorial CMS for the Ukrainian Welcome Centre, built with Python 3.12, Django 5.2 LTS and Wagtail 7.4 LTS. This handover includes the application source, templates, static assets, migrations and tests. The [handover release](https://github.com/vldkurov/uwc-connect-handoff/releases/tag/handoff-2026-12-11) provides the sanitized content and image bundle for a fresh demo.

## Run locally

Install Python 3.12, [uv](https://docs.astral.sh/uv/), Make, curl and unzip. On Windows, run the following in WSL. Start with a fresh checkout and leave `DATABASE_URL` unset to use the local SQLite database.

```sh
git clone https://github.com/vldkurov/uwc-connect-handoff.git
cd uwc-connect-handoff

mkdir -p assets
asset_url=https://github.com/vldkurov/uwc-connect-handoff/releases/download/handoff-2026-12-11
asset_dir=$(mktemp -d)
(
  cd "$asset_dir" &&
  curl -fLO "$asset_url/uwc-demo.json" &&
  curl -fLO "$asset_url/uwc-media.zip" &&
  curl -fLO "$asset_url/SHA256SUMS.txt" &&
  shasum -a 256 -c SHA256SUMS.txt
) &&
cp "$asset_dir/uwc-demo.json" assets/legacy-content.json &&
unzip -q "$asset_dir/uwc-media.zip" &&
make setup &&
make run
```

- Website: [English](http://127.0.0.1:8001/en/) and [Ukrainian](http://127.0.0.1:8001/uk/).
- CMS: [Wagtail admin](http://127.0.0.1:8001/cms/) and [editorial workspace](http://127.0.0.1:8001/cms/editorial/).
- `make setup` creates local accounts for the owner, publisher and contributor roles. Find their generated passwords in `var/LOCAL_ACCESS.md`. Keep that file private.
- Local development uses `var/db.sqlite3` and `media/`, with no cloud credentials required. Rerunning `make setup` preserves existing editorial work and passwords.

## Content and editorial workflow

The demo rebuilds from the sanitized UWC handover fixture and 47 original images. It has English and Ukrainian page trees, articles, a directory, events, search and test donation pages. It retains the source wording and original visibility of imported content. Historical material is flagged for factual review.

Contributors edit and submit drafts. Publishers approve and publish them. Owners manage the CMS. Translation pairs share a relationship, while each language has its own revisions and publication state.

The release reconstructs the initial demo. Edits, uploads and accounts created later in the hosted CMS aren’t included. To move an existing installation, transfer its own PostgreSQL backup and corresponding media separately through a private channel.

## Develop and test

```sh
uv sync --locked
make check
```

The test suite uses synthetic data and runs without the release assets. To run the PostgreSQL suite, provision a disposable PostgreSQL test database and set `TEST_DATABASE_URL` before running:

```sh
uv run pytest --ds=config.settings.test_postgres
```

| Path | Purpose |
| --- | --- |
| `cms/` | Wagtail page types, import, editorial tools and donation flows |
| `config/settings/` | Local, test, production and hosted demo settings |
| `templates/`, `static/` | Website templates, styling, scripts, branding and fonts |
| `tests/` | Unit and integration tests |

## Hosting

For a new host, use the production settings as a starting point. Supply your own PostgreSQL database, provision persistent media storage and provide the environment variables listed in [`.env.example`](.env.example). The application exposes `config.wsgi:application` for Gunicorn and `/health/` for database readiness. Run migrations and collect static files before serving traffic. Arrange database and media backups, outbound email and scheduled publishing with the chosen host.

For a temporary Render demo, [`render.yaml`](render.yaml) defines a separate free web service and PostgreSQL database. Supply a team-owned Cloudinary credential in the Render Dashboard. The Blueprint generates fresh secrets, imports the demo once and stores hosted originals and renditions in Cloudinary. See [Render’s free-tier limits](https://render.com/docs/free#free-postgres) for database expiry.

Local and Render demo donations are simulated. Real recurring payments require a separate integration.

The UWC branding, photographs and content retain their original ownership. Inter is distributed under the [SIL Open Font License](static/fonts/OFL.txt).
