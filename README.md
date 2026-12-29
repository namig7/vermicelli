<div align="center" width="100%">
    <picture>
        <source media="(prefers-color-scheme: light)" srcset="./deploy/logo-light-theme.png">
        <img src="./static/public/logo-vermicelli-w.svg" width="128" alt="Vermicelli logo">
    </picture>
</div>

# Vermicelli

**The release control room for teams that ship many applications.** Self-hosted, open source.

Vermicelli started as a version counter. Version 3 follows a release from the commit to production: it numbers every release, checks what each environment actually runs and whether it is healthy, and shows who changed what along the way.

**[Website](https://namig7.github.io/vermicelli/)** · [Install](https://namig7.github.io/vermicelli/install.html) · [Documentation](https://namig7.github.io/vermicelli/docs.html) · [Docker Hub](https://hub.docker.com/r/namigg/vermicelli)

[![GitHub](https://img.shields.io/badge/GitHub-181717?style=flat&logo=github&logoColor=white)](https://github.com/namig7/vermicelli)
![GitHub License](https://img.shields.io/github/license/namig7/vermicelli)
![GitHub last commit](https://img.shields.io/github/last-commit/namig7/vermicelli)
![GitHub top language](https://img.shields.io/github/languages/top/namig7/vermicelli)
[![CodeFactor](https://www.codefactor.io/repository/github/namig7/vermicelli/badge)](https://www.codefactor.io/repository/github/namig7/vermicelli)
[![Docker Pulls](https://img.shields.io/docker/pulls/namigg/vermicelli)](https://hub.docker.com/r/namigg/vermicelli)
![Docker Image Size](https://img.shields.io/docker/image-size/namigg/vermicelli/latest)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./static/guide/dark/overview.webp">
    <img src="./static/guide/light/overview.webp" width="880" alt="The Vermicelli overview: deployments up, uptime, applications on the latest version and activity">
  </picture>
</p>

## What's new in 3.0.0

A new design, a new overview and much more than version numbers: deployments and health, release timelines, people and access, notifications, three languages and built-in documentation. See [CHANGELOG.md](CHANGELOG.md) or *What's new* in the app.

## Features

**Release**
- Semantic versions (`MAJOR.MINOR.PATCH`) with pre-release and build parts in your own pattern.
- One API call from CI per release, with a separate API key per increment; release notes and the commit are saved with each version.
- A timeline of every version with search, filters, export and version comparison; links to commits and the latest build of each repository branch (GitHub, GitLab, Bitbucket, Gitea).

**Watch**
- Deployments in four environment types (Development, Testing, Staging, Production); scheduled checks of each deployment's address, `/version` and `/health`.
- Proof of what runs: a release is verified when a healthy deployment reports its version and the commit it was built from. The same version from other code is flagged.
- A pipeline view of which version runs where, environments behind the latest release and staging → production time.
- Application health per environment: 30-day uptime, outages and recovery time.
- Public status pages per project and version badges for READMEs.

**Work together**
- Projects with managers and operators, read-only or read-write access per application, project statuses and pins.
- An overview for each person: starred applications, an activity feed, *Needs attention* with one-click checks, and charts.
- Notifications in the header, email, and Slack, Teams or JSON webhooks per project: signed, repeated until they arrive, with a log.
- AI assistants: Claude Code, Codex and other MCP clients can ask what runs where, compare environments, find the release of a commit, look into an outage and sum up the releases of a week. Read only, with personal keys.
- Email through your SMTP server (optional): password reset from the sign-in page, invitations for new users, address confirmation at sign-up and outage messages to the application owner and the on-call contact.
- An activity log of every change: who, what and when.

**Run it your way**
- SQLite or PostgreSQL; Docker, Compose, Kubernetes or systemd.
- Encrypted backups by hand or on a schedule, server logs and system settings for administrators.
- Sign-in protection against password guessing.
- English, Spanish and Russian; light and dark themes; personal preferences (time zone, date format, start page, table density).
- A command palette (`Ctrl` + `K`) and keyboard shortcuts (`?`) for everything.
- *Send feedback* files a GitHub issue from inside the app.

## Documentation

Open **Documentation** from the account menu, the footer or the command palette. It walks through setup and every page in English, Spanish and Russian, with screenshots in the light and dark themes (`static/guide/light/` and `static/guide/dark/`, fictional demo data). The text lives in `templates/docs/<language>.html`.

## Website

The public website (landing page, install guide, documentation in three languages and the changelog) is built from this repository, so it never drifts from the app:

```bash
python3 scripts/build_site.py _site       # then open _site/index.html, or: python3 -m http.server -d _site
```

`site/` holds the page templates and styles; the documentation comes from `templates/docs/`, the changelog from `CHANGELOG.md`, the version from `APP_VERSION` in `core.py`, and the screenshots and design tokens from `static/`. [`.github/workflows/pages.yml`](.github/workflows/pages.yml) publishes it to GitHub Pages on every push to `master` that touches those files.

## Getting Started

> [!WARNING]
> `.env` file should be created prior. You can start from `.env.example`.

The minimum content of the `.env`:

```yaml
# Flask secret key
SECRET_KEY=your_secret_key
SESSION_TYPE=filesystem

# DB Configuration
DB_ENGINE=sqlite
DB=verdb
```

Vermicelli targets Python 3.14.5. If you use `pyenv` or another version manager, the repository includes `.python-version`.

Quick start (local development, SQLite). To run Vermicelli on a server, follow [Installation](#installation) instead: each option there starts the app for you, and `python main.py` is not part of any of them.

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_db.py
python main.py
```

Then open `http://localhost:8000`. The first visit opens initial setup, where you create the first administrator. `python main.py` reloads code and templates when files change (`FLASK_RELOAD=0` turns that off; the Docker image does). `FLASK_DEBUG=1` also enables the interactive debugger — local development only, because it runs code sent from the browser.

### Trying the deployment checks

Each deployment is checked on its interval (System settings, or per deployment): Vermicelli requests its base URL, `/version` and `/health`. `/version` may answer JSON with `version` (and `environment`, which fills in a deployment left on Auto-detect, and `commit`, which is compared with the commit of the release) or plain text such as `1.2.0`; `/health` answers JSON with `status` (`ok`, `healthy`, `up` or `pass` mean healthy). Without a `/health` endpoint the deployment is judged by its base URL. A failed check is repeated once a few seconds later before the deployment counts as down, and a project webhook hears when it goes down and when it recovers.

#### Without real services: Mockaroni

[Mockaroni](https://github.com/namig7/mockaroni) is a small companion tool for this: fake deployments that you control from a web page. It works on its own, with any tool, in [Docker](https://hub.docker.com/r/namigg/mockaroni) or with Python 3.10 or newer.

```bash
docker run -d --name mockaroni \
  -p 127.0.0.1:9100-9130:9100-9130 \
  -v mockaroni-data:/data \
  namigg/mockaroni
```

Or without Docker:

```bash
git clone https://github.com/namig7/mockaroni.git
cd mockaroni
python3 mockaroni.py serve
```

The control page is `http://127.0.0.1:9100`, the deployments use the ports from 9101 up.

1. Add a fake deployment, for example `http://127.0.0.1:9101`, as a deployment in Vermicelli. If Vermicelli runs in a container too, put both in one Docker network and use `http://mockaroni:9101`.
2. Change its version or mode (`down`, `slow`, `degraded`, `wrong-commit`…) and check it again to see how drift, outages and *Needs attention* react.
3. To record its releases in Vermicelli, set a release hook in Mockaroni: `POST /app/<id>/update_version` with the `X-API-Key` header of a version increment. Vermicelli then gives out the version numbers.

Mockaroni has no sign-in, so keep it off the internet. Its [`deploy/release.py`](https://github.com/namig7/mockaroni/blob/main/deploy/release.py) is also an example of CI/CD for a Vermicelli that only your local network can reach.

### Database migrations

The schema is managed with [Alembic](https://alembic.sqlalchemy.org/). The app applies pending migrations automatically on startup and on the first request, so upgrading usually needs no manual step. Existing databases created before Alembic are adopted by the baseline migration without data loss.

```bash
python scripts/init_db.py      # apply all migrations (same as: alembic upgrade head)
python scripts/reset_db.py     # drop every table and migrate from scratch
python scripts/seed_demo.py    # add sample projects, applications, releases and deployments (existing users untouched)
python scripts/seed_demo.py --remove   # remove those sample projects and applications again
alembic current                # show the applied revision
alembic check                  # verify the models match the migrations
```

After changing a model, create a migration and review it before committing:

```bash
alembic revision --autogenerate -m "describe the change"
```

## Project layout

| Path | What it holds |
|------|---------------|
| `main.py` | Entrypoint: builds the app and registers the blueprints |
| `core.py` | App configuration, models, permissions and shared helpers |
| `blueprints/` | Routes, one module per area: `auth`, `pages`, `apps`, `projects`, `users`, `system` |
| `migrations/` | Alembic migrations (`alembic.ini` at the root) |
| `templates/` | Jinja templates; every page extends `base.html` |
| `static/css/` | `tokens.css` (design tokens), `tailwind.css` (purged utilities), `components.css`, `shell.css` (signed-in shell), `unified.css` (final theme layer), `pages/*.css` |
| `static/js/` | Shared scripts and `pages/*.js` for page-specific behaviour |
| `static/i18n/` | Interface translations (`es.json`, `ru.json`) used by `static/js/i18n.js` |
| `deploy/` | Docker Compose (SQLite, PostgreSQL), Kubernetes, systemd and nginx (HTTPS and plain HTTP) examples |
| `scripts/` | `init_db.py`, `reset_db.py`, `seed_demo.py`, `check_deployments.py` (checks from cron), `build_site.py` (the website), `purge_tailwind.py`, `unify_icons.py` |
| `site/` | Website templates and styles, built by `scripts/build_site.py` |

### Translations

The templates and scripts are written in English. When a user's language is Spanish or Russian, `base.html` embeds `static/i18n/<language>.json` and `static/js/i18n.js` translates text and the `placeholder`, `title`, `aria-label` and `alt` attributes as the page renders, including content loaded later and dialogs. To translate a new string, add the exact English text as a key to both files. Keys with `{n}` (a number) or another `{name}` (any text) are patterns, for example `"{n}h ago": "{n} ч назад"`. Mark user content with `data-i18n-skip` so it is never translated. The documentation is written separately for each language in `templates/docs/`.

Styles use a purged local build of Tailwind 2.2.19 (`static/css/tailwind.css`, about 22 KB) instead of the CDN. After adding new utility classes to markup, rebuild it from the full stylesheet in the `tailwindcss@2.2.19` npm package:

```bash
python3 scripts/purge_tailwind.py path/to/tailwind.min.css
```

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | — | Signs sessions. Long, random and the same for every worker. |
| `DB_ENGINE`, `DB` | `sqlite`, `verdb` | Database; for PostgreSQL also `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_SSLMODE`. |
| `VERMICELLI_BACKUP_DIR` | `backups` next to the SQLite file, else in `instance/` | Folder of the scheduled backups. |
| `VERMICELLI_TRUSTED_PROXIES` | — | How many reverse proxies stand in front of Vermicelli, so the sign-in limit sees the visitor's address. Not needed for one proxy on the same machine. |
| `VERMICELLI_SCHEDULER` | `1` | `0` turns off the built-in deployment checks, repository sync, alerts, webhook retries and backups, for example when cron runs `scripts/check_deployments.py`. |
| `GITHUB_TOKEN`, `GITLAB_TOKEN`, `BITBUCKET_TOKEN`, `GITEA_TOKEN` | — | Optional read-only tokens for private repositories and higher API limits when reading branches and builds. Each token is sent only to its own server: github.com, gitlab.com, bitbucket.org or the address below. |
| `GITHUB_URL`, `GITLAB_URL`, `GITEA_URL` | github.com, gitlab.com, — | Address of your own GitHub Enterprise, GitLab or Gitea/Forgejo server, for example `https://git.example.com`. `GITEA_TOKEN` is used only when `GITEA_URL` is set. |
| `VERMICELLI_REPOSITORY_SYNC` | `60` | Minutes between automatic reads of linked repositories; `0` leaves only the refresh button. |
| `VERMICELLI_FEEDBACK_TOKEN` | — | Optional. Lets *Send feedback* file the GitHub issue directly (a classic token with `public_repo`). Without it the form opens a prefilled issue on GitHub. |
| `FLASK_RELOAD`, `FLASK_DEBUG` | — | Local development only. |

## Installation

Pick the option that fits; all of them run the same app. Ready-made files live in [`deploy/`](deploy/).

| Option | Best for | Database |
| --- | --- | --- |
| [Docker](#docker) | Trying it out, small teams | SQLite in a volume |
| [Docker Compose](#docker-compose) | A server you manage with Compose | SQLite or PostgreSQL |
| [Kubernetes](#kubernetes) | Clusters | SQLite on a volume, or external PostgreSQL |
| [Python and systemd](#python-and-systemd) | A VM without containers | SQLite or PostgreSQL |
| [Local development](#getting-started) | Working on Vermicelli itself | SQLite |

Whatever you choose: set a long random `SECRET_KEY` (sessions break if it changes or differs between workers), and put HTTPS in front of the app — [`deploy/nginx.conf`](deploy/nginx.conf) is a working reverse-proxy example. The first visit opens initial setup, where you create the first administrator. Migrations run automatically on start.

### Docker

```bash
mkdir -p data
docker run -d --name vermicelli --restart unless-stopped \
  -p 8000:8000 \
  -e SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')" \
  -e DB_ENGINE=sqlite -e DB=/app/data/verdb \
  -v "$(pwd)/data:/app/data" \
  namigg/vermicelli:latest
```

The database is stored at `./data/verdb.db` on the host, so it survives container upgrades (`docker pull` and recreate the container).

### Docker Compose

```bash
cp .env.example .env                                   # set SECRET_KEY
docker compose -f deploy/docker-compose.sqlite.yaml up -d
```

With PostgreSQL (also set `POSTGRES_PASSWORD` in `.env`):

```bash
docker compose -f deploy/docker-compose.postgres.yaml up -d
docker compose up -d            # same setup, using docker-compose.yaml at the repository root
```

Vermicelli starts once PostgreSQL accepts connections. To use an existing PostgreSQL server instead, run the Docker command above with `DB_ENGINE=postgres` and the `DB_*` values from `.env.example`.

### Kubernetes

```bash
kubectl create namespace vermicelli
kubectl -n vermicelli create secret generic vermicelli-env \
  --from-literal=SECRET_KEY="$(openssl rand -hex 32)"
kubectl -n vermicelli apply -f deploy/kubernetes.yaml
kubectl -n vermicelli port-forward svc/vermicelli 8000:80   # or add an Ingress
```

[`deploy/kubernetes.yaml`](deploy/kubernetes.yaml) runs one replica with SQLite on a persistent volume. For more replicas use PostgreSQL: add `DB_ENGINE=postgres` and the `DB_*` values to the Secret, drop the volume and raise `replicas`.

### Python and systemd

```bash
sudo apt install -y git python3-venv                   # Debian/Ubuntu; a new system has no venv module
sudo useradd --system --home /opt/vermicelli vermicelli
sudo git clone https://github.com/namig7/vermicelli /opt/vermicelli
cd /opt/vermicelli
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
sudo cp .env.example .env
sudo sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')|" .env
sudo chown -R vermicelli:vermicelli /opt/vermicelli
sudo cp deploy/vermicelli.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now vermicelli
```

Gunicorn listens on `127.0.0.1:8000` only, so the site cannot be opened from another machine until nginx is in front of it: [`deploy/nginx.conf`](deploy/nginx.conf) for HTTPS on a domain, or [`deploy/nginx-http.conf`](deploy/nginx-http.conf) for plain HTTP on an internal network or a test machine opened by its IP address:

```bash
sudo apt install -y nginx
sudo cp deploy/nginx-http.conf /etc/nginx/conf.d/vermicelli.conf   # or nginx.conf, with your domain and certificates
sudo rm -f /etc/nginx/sites-enabled/default                         # nginx's welcome page also claims port 80
sudo nginx -t && sudo systemctl reload nginx
```

The last command starts Vermicelli: the unit applies database migrations once (`scripts/init_db.py`) and then starts two gunicorn workers. Check that it is running:

```bash
systemctl status vermicelli
journalctl -u vermicelli -f
curl -I http://127.0.0.1:8000/        # a 302 to initial setup means it works
```

Then open the site through nginx and create the first administrator. With SQLite the database is created as `/opt/vermicelli/instance/verdb.db`. Initial setup saves its settings to `.env`, and both workers switch to them at once; no restart is needed. After you change `.env` yourself, run `sudo systemctl restart vermicelli`.

To update, run git and pip as the service user, so every file stays writable by the service:

```bash
cd /opt/vermicelli
sudo -u vermicelli git pull
sudo -u vermicelli .venv/bin/pip install -r requirements.txt
sudo cp deploy/vermicelli.service /etc/systemd/system/ && sudo systemctl daemon-reload
sudo systemctl restart vermicelli
```

Do not run `python main.py` on this server: the service already holds port 8000, and the files in `/opt/vermicelli` belong to the `vermicelli` user. Started as your own user, `main.py` stops with a message that names the folders it cannot write. To run it by hand for debugging, stop the service first and use the virtualenv as that user:

```bash
sudo systemctl stop vermicelli
cd /opt/vermicelli && sudo -u vermicelli .venv/bin/python main.py
```

### Building the image

```bash
docker build -t vermicelli:local .
docker build --build-arg PYTHON_VERSION=3.14.11 -t vermicelli:local .   # pin Python in CI
```

The container applies database migrations and then runs gunicorn with one process and eight threads. `WEB_THREADS` and `WEB_CONCURRENCY` (processes; set `SECRET_KEY` as well) change that, `PORT` changes the port inside the container.

Use `vermicelli:local` in place of `namigg/vermicelli:latest` in any option above.

### Database commands in a container

```bash
docker exec vermicelli python scripts/init_db.py     # apply migrations
docker exec vermicelli python scripts/seed_demo.py   # add sample data
docker exec vermicelli python scripts/reset_db.py    # drop every table and start over
```

### Publishing the image

Pushing a tag such as `v3.1.0` runs [`.github/workflows/docker-publish.yml`](.github/workflows/docker-publish.yml). It checks that the tag equals `APP_VERSION`, starts the image once as a test and pushes `namigg/vermicelli` as `3.1.0`, `3.1` and `latest` for amd64 and arm64. The environment `Vermicelli-DockerHub` (repository Settings → Environments) holds the variable `DOCKERHUB_USERNAME` and the secret `DOCKERHUB_TOKEN` (a Docker Hub access token with Read & Write).

```bash
git tag v3.1.0 && git push origin v3.1.0
```

The image is then copied to GitHub Packages (`ghcr.io/namig7/vermicelli`) with the same tags. To copy a version that is already on Docker Hub, run the *Docker image* workflow by hand and enter the version.

The text of the Docker Hub page is in [`deploy/docker-hub.md`](deploy/docker-hub.md); paste it there after changing it.

By hand, on a computer with Docker:

```bash
docker login -u namigg
docker buildx create --use --name vermicelli
docker buildx build --platform linux/amd64,linux/arm64 --pull --build-arg VERSION=3.1.0 \
  -t namigg/vermicelli:3.1.0 -t namigg/vermicelli:3.1 -t namigg/vermicelli:latest --push .
```

More options and troubleshooting are in the [documentation](https://namig7.github.io/vermicelli/docs.html) (also inside the app) and the [wiki](https://github.com/namig7/vermicelli/wiki).

## Releasing from CI

Create an increment on an application, store its API key as a CI secret and call the API after each build:

```bash
curl -X POST "https://vermicelli.example.com/app/APP_ID/update_version" \
  -H "X-API-Key: $VERMICELLI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"release_notes": "Add Apple Pay support", "commit": "'"$GITHUB_SHA"'"}'
# {"new_version": "2.5.0", ...}
```

`update.sh` wraps the same request:

```bash
./update.sh --appid 10 --apikey "$VERMICELLI_API_KEY" --releasenotes "$RELEASE_NOTES" --url https://vermicelli.example.com
```

Optional flags: `--commit <sha>` (also read from `$GITHUB_SHA`, `$CI_COMMIT_SHA`, `$GITEA_SHA` or `$BITBUCKET_COMMIT`) and `--prerelease <label>`. Use your CI's commit message for `--releasenotes`, for example `$GITHUB_EVENT_HEAD_COMMIT_MESSAGE` on GitHub or `$CI_COMMIT_MESSAGE` on GitLab; without notes the version stores `No release notes available.`

### Checking that the release was deployed

A version that CI creates may never reach a server (the deploy job failed, the rollout was rolled back). Vermicelli marks a release **verified** the first time a deployment that passes its health check reports that version, and shows it in the version history. Overview lists under **Needs attention**, with what to do: the newest release if no healthy deployment reports it within the rollout window (System settings, 1 hour by default), deployments still on an older release after that window, and at once any deployment that reports a version that was never released (with **Record** to add it to the history when it is newer than the latest release).

Every release item in Needs attention has **Options**. Vermicelli does not deploy or roll back anything: the item says what to do with your own deploy tool, and the options are what can be done here.

| Option | What it does |
| --- | --- |
| **Check now** | Asks the deployment for its version and health, shows the answer in the dialog, and closes the item if the problem is gone |
| **Record X as a release** | Adds a version that a deployment already runs to the release history. Suggested when it is the next patch, minor or major after the latest release; a version that skips numbers or a pre-release gets a warning |
| **Hide while I deploy / roll back** | Hides the item for the rollout window. It returns if the deployment still reports the same version |
| **Hide until the next release** | For a deployment that stays on an older release on purpose |
| **Hide until the version changes** | For a test or hotfix build that stays without being released (warned on production) |
| **Hide for a while** | 1 h to 3 days, for a slow or scheduled rollout of the latest release |
| **Mark X as withdrawn** | For a release that will not ship: the deploy failed, the build is broken or the bump was a mistake |

Marking a release as withdrawn changes the release history in Vermicelli only; tags, images, registries and servers stay as they are. The release stays in the history marked *Withdrawn*, it is no longer expected on any deployment, deployments are compared with the release before it, and a deployment that still runs it is listed. Its number is never reused (the next increment comes after it), because it may already be on tags, artifacts or images. **Undo withdrawal** in the version history reverts it. Hidden items are listed under *hidden items* with **Show again**.

CI asks with the same API key:

```bash
curl -H "X-API-Key: $VERMICELLI_API_KEY" \
  "https://vermicelli.example.com/app/APP_ID/release_status?version=2.5.0&environment=production"
# {"status": "verified", "verified": true, "verified_in": "Production · prod-eu", "deployments": [...], ...}
```

While the newest release is not verified, each request also checks the deployments (at most every 10 seconds), so CI does not wait for the next scheduled check. A deployment that is down while it is being updated does not lower its uptime or send an alert this way. Deployments set to manual checks only are not checked.

`status` is one of `verified`, `pending` (no deployment reports it yet), `failing` (reported, but the health check fails), `overdue` (not reported within the rollout window), `skipped` (a newer release was deployed instead), `untracked` (replaced before the deployments were first checked), `withdrawn` or `unmonitored` (the application has no deployments). `update.sh` can wait and fail the job:

```bash
./update.sh --appid 10 --apikey "$VERMICELLI_API_KEY" --url https://vermicelli.example.com --wait-verified 900 --environment production
./update.sh --appid 10 --apikey "$VERMICELLI_API_KEY" --url https://vermicelli.example.com --verify 2.5.0 --wait-verified 600   # check only
# add --require-commit to accept only a deployment that also reports the released commit
```

## History

Vermicelli has been Python from the start, but each major version was a new take on the idea.

| Version | Made with | Stack | What it was |
| --- | --- | --- | --- |
| **1** (2022) | Written by hand | Python 3.9, FastAPI, SQLAlchemy, PostgreSQL, Jinja2 | A small REST API prototype for simple versioning, with one page that shows an application and its version |
| **2** (2024–2026) | Reworked with ChatGPT and Codex | Flask, SQLAlchemy, PostgreSQL or SQLite, Tailwind CSS, Docker | A real version counter: a web interface with applications, projects and release history, and version updates from CI. Later users and roles, API keys, deployments, repository branches and encrypted backups |
| **3** (since December 2026) | Reworked with Claude Code | Flask split into modules, SQLAlchemy with Alembic migrations, SQLite or PostgreSQL, gunicorn, its own design system | A release control room: scheduled health checks, uptime, a pipeline of every environment, verified releases, notifications, status pages, three languages and built-in documentation |

## License

[MIT](LICENSE)

The avatar letters use the *Aldentica* pasta font by Alex Testere & Pauliina Siniauer ([SaveurMagazine/pastafont](https://github.com/SaveurMagazine/pastafont)). The font is theirs and is not covered by the MIT license.
