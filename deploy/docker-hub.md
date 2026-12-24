<p align="center">
  <img src="https://raw.githubusercontent.com/namig7/vermicelli/master/static/guide/light/overview.webp" width="880" alt="The Vermicelli overview">
</p>

# Vermicelli

**The release control room for teams that ship many applications.** Self-hosted, open source.

Vermicelli numbers every release, checks what each environment actually runs and whether it is healthy, and shows who changed what along the way.

[Website](https://namig7.github.io/vermicelli/) · [Install](https://namig7.github.io/vermicelli/install.html) · [Documentation](https://namig7.github.io/vermicelli/docs.html) · [GitHub](https://github.com/namig7/vermicelli) · [Changelog](https://github.com/namig7/vermicelli/blob/master/CHANGELOG.md)

## Features

- **Release from CI** with one API call: semantic versions, release notes and the commit are saved with each release.
- **See what runs where** across Development, Testing, Staging and Production, and which environments are behind.
- **Watch health**: scheduled checks of each deployment, 30-day uptime, outages, public status pages and version badges.
- **Work together**: projects, access per application, an activity log, and Slack, Teams or JSON webhooks.
- **Run it your way**: SQLite or PostgreSQL, encrypted backups, light and dark themes, English, Spanish and Russian.

## Tags

| Tag | What you get |
| --- | --- |
| `latest` | The newest release |
| `3.0` | The newest 3.0.x release |
| `3.0.2` and other full versions | Exactly that release |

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

Ready-made files for [PostgreSQL](https://github.com/namig7/vermicelli/blob/master/deploy/docker-compose.postgres.yaml), [Kubernetes](https://github.com/namig7/vermicelli/blob/master/deploy/kubernetes.yaml) and [nginx with HTTPS](https://github.com/namig7/vermicelli/blob/master/deploy/nginx.conf) are on GitHub.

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

## Help

Questions and bugs: [GitHub issues](https://github.com/namig7/vermicelli/issues). License: [MIT](https://github.com/namig7/vermicelli/blob/master/LICENSE).
