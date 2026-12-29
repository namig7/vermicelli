<img src="https://raw.githubusercontent.com/namig7/vermicelli/master/deploy/docker-hub-logo.png" width="816" alt="Vermicelli logo">

# Vermicelli

**The release control room for teams that ship many applications.** Self-hosted, open source.

Vermicelli started as a version counter. Version 3 follows a release from the commit to production: it numbers every release, checks what each environment actually runs and whether it is healthy, and shows who changed what along the way.

**[Website](https://namig7.github.io/vermicelli/)** · [Documentation](https://namig7.github.io/vermicelli/docs.html) · [GitHub](https://github.com/namig7/vermicelli) · [What's new](https://namig7.github.io/vermicelli/changelog.html)

[![GitHub · MIT license · amd64 and arm64 · SQLite or PostgreSQL](https://raw.githubusercontent.com/namig7/vermicelli/master/deploy/docker-hub-badges.svg)](https://github.com/namig7/vermicelli)

<p align="center">
  <img src="https://raw.githubusercontent.com/namig7/vermicelli/master/static/guide/light/overview.webp" width="880" alt="The Vermicelli overview: deployments up, uptime, applications on the latest version and activity">
</p>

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
- An activity log of every change: who, what and when.

**Run it your way**
- SQLite or PostgreSQL, on Intel and ARM.
- Encrypted backups by hand or on a schedule, server logs and system settings for administrators.
- Sign-in protection against password guessing.
- English, Spanish and Russian; light and dark themes; personal preferences (time zone, date format, start page, table density).
- A command palette (`Ctrl` + `K`) and keyboard shortcuts (`?`) for everything.
- *Send feedback* files a GitHub issue from inside the app.

<p align="center">
  <img src="https://raw.githubusercontent.com/namig7/vermicelli/master/static/guide/light/overview-pipeline.webp" width="880" alt="The pipeline: which version runs in each environment">
</p>

## Tags

| Tag | What you get |
| --- | --- |
| `latest` | The newest release |
| `3.1` | The newest 3.1.x release |
| `3.1.0` and other full versions | Exactly that release |

Every tag is built for `linux/amd64` and `linux/arm64`.

## Quick start

Create a secret key once and keep the file. It signs sessions and encrypts release keys, so a new one signs everybody out.

```bash
mkdir -p data
echo "SECRET_KEY=$(openssl rand -hex 32)" > vermicelli.env
```

```bash
docker run -d --name vermicelli --restart unless-stopped \
  -p 8000:8000 \
  --env-file vermicelli.env \
  -e DB_ENGINE=sqlite -e DB=/app/data/verdb \
  -v "$(pwd)/data:/app/data" \
  namigg/vermicelli:latest
```

Open `http://localhost:8000` and create the first administrator. The database is `./data/verdb.db` on your computer.

## Docker Compose

With SQLite, using the same `vermicelli.env`:

```yaml
services:
  vermicelli:
    image: namigg/vermicelli:latest
    container_name: vermicelli
    restart: unless-stopped
    env_file: vermicelli.env
    environment:
      DB_ENGINE: sqlite
      DB: /app/data/verdb
    ports:
      - "8000:8000"
    volumes:
      - ./data:/app/data
```

With PostgreSQL, add `POSTGRES_PASSWORD=...` to a file named `.env` next to `compose.yaml`:

```yaml
services:
  postgres:
    image: postgres:17
    restart: unless-stopped
    environment:
      POSTGRES_DB: verdb
      POSTGRES_USER: vermicelli
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U vermicelli -d verdb"]
      interval: 5s
      timeout: 5s
      retries: 10

  vermicelli:
    image: namigg/vermicelli:latest
    restart: unless-stopped
    env_file: vermicelli.env
    environment:
      DB_ENGINE: postgres
      DB: verdb
      DB_USER: vermicelli
      DB_PASSWORD: ${POSTGRES_PASSWORD}
      DB_HOST: postgres
      DB_PORT: "5432"
      VERMICELLI_BACKUP_DIR: /app/backups
    ports:
      - "8000:8000"
    volumes:
      - ./backups:/app/backups   # scheduled backups
    depends_on:
      postgres:
        condition: service_healthy

volumes:
  postgres_data:
```

Start either one with `docker compose up -d`. On a server, put a reverse proxy with HTTPS in front of port 8000.

## Settings

| Variable | Meaning |
| --- | --- |
| `SECRET_KEY` | A long random string. Keep it the same between restarts. |
| `DB_ENGINE` | `sqlite` or `postgres` |
| `DB` | `/app/data/verdb` for SQLite in the volume, or the PostgreSQL database name |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE` | The PostgreSQL connection |
| `PORT` | The port inside the container, `8000` by default |
| `WEB_THREADS`, `WEB_CONCURRENCY` | Threads (8) and processes (1) of the web server |

## Update

Back up `./data` or your PostgreSQL database first. Then download the new image, remove the container and run the same `docker run` command again. Database migrations run on start.

```bash
docker pull namigg/vermicelli:latest
docker rm -f vermicelli
```

## Commands in the container

```bash
docker logs -f vermicelli                            # server log
docker exec vermicelli python scripts/seed_demo.py   # add sample data to try it out
```

## Help

Questions and bugs: [GitHub issues](https://github.com/namig7/vermicelli/issues). License: [MIT](https://github.com/namig7/vermicelli/blob/master/LICENSE).
