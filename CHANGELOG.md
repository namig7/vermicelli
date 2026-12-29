# Changelog

All notable changes to Vermicelli. Versions follow [Semantic Versioning](https://semver.org/).
The version shown in the app comes from `APP_VERSION` in `core.py`; keep the two in step.

## 3.4.0

- **AI assistants (MCP).** Claude Code, Codex and other assistants that support the Model Context Protocol can read Vermicelli at `/mcp`: applications, one application in detail, the difference between two environments, releases, the release a commit went out with, *Needs attention* and recent events. They can also investigate an outage (errors, the version before it, the releases and commits that came just before), compare uptime and response time by day and by version, and sum up what was released across applications.
- **Personal access keys** in *Settings → AI assistants*. A key only reads, sees only what its owner can see, works for 30 days, 90 days or a year, and is shown once. Creating one asks for the password. Setting a new password with a link from email deletes the keys, and they are not part of backups.
- **A log of requests.** People see what assistants asked with their keys under the keys, admins see all of it in *System settings → AI assistants*: when, with which key, which question, about what, whether it was answered and from where. Kept for 30 days, without the answers.
- Admins can stop all keys at once in the same place.
- Every failing check keeps its reason. Before, only the reason of the latest check was known.
- **Security.** Restoring a backup now ends every session. Before, a browser that was signed in could end up in the account that got the same number from the backup.
- **Faster.** The Overview and Projects pages ask the database about three times less. Browsers keep scripts and styles until they change, and the nginx examples compress them.
- An outage of a deployment whose `/health` answers without a status now ends when it answers again. Before, the application page showed it as ongoing.

## 3.3.0

- **Sign-in limit.** After 5 wrong passwords for an account from one address, the sign-in waits 15 minutes. One address trying many accounts, and one account tried from many addresses, are stopped after 30. Pauses are written to the change log; a new password ends them.
- **Scheduled backups.** An encrypted backup every day or week, read back and checked, with the last 3 to 60 kept and ready to download. Admins get an email and an item in *Needs attention* when one fails or was not made. `VERMICELLI_BACKUP_DIR` sets the folder.
- **Reliable webhooks.** A message that does not arrive is sent again five times over about nine hours, also after a restart. Each project shows its recent messages with the error and *Send again*.
- **Signed webhooks.** With a signing secret, every message carries an HMAC-SHA256 signature, a timestamp and a delivery number.
- **Alerts about releases.** Release items from *Needs attention* are sent by email to the owner and the on-call contact, and by webhook to projects that turn the new event on. Each problem is sent once; problems that exist at the time of the update are not sent.
- Scheduled checks, alerts and backups start with the server. Before, they waited for the first visitor after a restart.
- The visitor's address in *Active sessions* and the logs is the real one behind nginx on the same machine, instead of `127.0.0.1`.
- **Action needed** when a reverse proxy runs on another machine or in another container: set `VERMICELLI_TRUSTED_PROXIES=1` (the number of proxies). With PostgreSQL in Docker, mount a volume for the scheduled backups, as in the updated Compose files.

## 3.2.1

- The users list refreshes when you come back to its tab or window.

## 3.2.0

- **Email.** Connect an SMTP server in the new step of initial setup, which can be skipped, or in *System settings → Email*. A test message checks the settings before they are saved.
- **Password reset** from the sign-in page: a link that works once and for one hour. It needs email and the Vermicelli URL.
- **Invitations.** A new user chooses their own password with a link from email that works once and for 7 days. Until then the account is not active and has an orange ring in the lists; the invitation can be sent again from the user details.
- **Email confirmation.** With email on, people who sign up enter no password: they confirm their address with a link and then choose one. They can correct the address or ask for a new link.
- **One account per email address**, and you can sign in with the address or the username. Signing up with an address that was invited sends the invitation again; with one that has an account, a message to its owner. Existing accounts that share an address keep working, by username only, and are pointed out to admins.
- **Outage messages** to the owner of an application, and to its on-call contact if that is an email address, when a deployment goes down or comes back. On when email is on; one switch turns them off.
- The mail password is stored encrypted with `SECRET_KEY`, is never shown again and is not part of backups.

## 3.1.0

- **Commit verification.** When CI sends the commit and the deployment returns it on `/version`, a release is verified only if both the version and the commit match. The same version built from another commit is shown as *Deployed from another commit* and listed in *Needs attention*. Deployments that report no commit are compared by version, as before.
- The commit, with a link to the repository, is shown for each environment, the latest release, the deployments and the release timeline with its exports.
- `release_status` answers with `commit`, `commit_verified` and the commit of every deployment; `update.sh --require-commit` waits for the released commit.
- A release is verified within seconds of its deploy while CI waits for it: `release_status` checks the deployments itself instead of waiting for the next scheduled check.
- Every environment has its own color and the same label wherever it is named: releases, the timeline, deployments, outages, activity and notifications.
- The documentation shows how to try Vermicelli without real services, using [Mockaroni](https://github.com/namig7/mockaroni).
- The CI snippets send the commit. Fixed: the GitLab and Bitbucket snippets were not valid YAML.
- Backups keep the commit, verification and withdrawal of each version.
- Security: `GITLAB_TOKEN` and `GITEA_TOKEN` are sent only to their own server, not to any host in a repository link, and never follow a redirect to another server.
- **Action needed** for your own GitLab or Gitea/Forgejo server: set its address in `GITLAB_URL` or `GITEA_URL`, otherwise its token is no longer used. `GITHUB_URL` adds GitHub Enterprise.
- Branches and builds from Bitbucket Cloud, with an optional `BITBUCKET_TOKEN`.
- Fixed: the build status. GitHub Actions always showed *Pending*, GitLab and Gitea *Unknown*, and a failed build was *Unknown* on the application page.
- The build of every branch is shown in the repository table.
- Linked repositories are read every hour (`VERMICELLI_REPOSITORY_SYNC`), with far fewer requests. Large repositories are filled in over several reads.
- Clearer messages when a repository cannot be read.

## 3.0.2

- Fixed: the Docker, Compose and Kubernetes setups with SQLite in `data/` did not start, because the path was looked up inside `instance/`.

## 3.0.1

- Security: the Docker image is built on the current Python 3.14 and Debian packages and no longer contains pip.
- Security: Werkzeug 3.1.9 (CVE-2026-102598, affects Windows only). psycopg2-binary 2.9.13.

## 3.0.0

Vermicelli is now a release control room: versions, environments, deployment health and the people behind every change, in one place.

### A new overview
- Four headline numbers: deployments up, 30-day uptime, applications on the latest version and time to production.
- My applications with stars, an activity feed you can mark as seen, and a *Needs attention* list with one-click checks.
- A pipeline view of every environment (Dev → Test → Stage → Prod) with drift and releases behind.
- Release activity and time-to-production charts. Pick the modules you want and filter by project.

### Deployments and health
- Four environment types and scheduled checks of each deployment's version and health endpoints.
- Application health per environment: 30-day uptime, outages and time to recover.
- A public status page per project and a version badge per application.

### Releases
- Release from CI with increment keys; pre-release and build labels with your own pattern. Admins can set a version by hand to repair history.
- A release timeline with search, filters and export, version comparison and commit links.
- Repository branches from GitHub, GitLab or Gitea with the last commit and build status.

### People and access
- Projects with managers and operators, access per application, project statuses and pins.
- The Docker image runs gunicorn instead of the development server, checks its own health and is built for amd64 and arm64.
- The overview asks the database far less often. Withdrawn releases no longer count as the latest version in lists and project details.
- Links to the Vermicelli website in the footer, on the sign-in and status pages, in About and in the command palette.
- Avatars with pasta letters: your initials or one letter you pick.
- Profiles with avatars and job details. Admins open anyone's details from any username.
- Notifications in the header, plus Slack, Teams or JSON webhooks per project.

### Made for every day
- A new design with light and dark themes, in English, Spanish and Russian.
- A command palette (`Ctrl` + `K`) and keyboard shortcuts (`?`).
- Your own language, time zone, date format, start page and table density; active sessions per device.
- Documentation inside the app (English, Spanish and Russian, screenshots in both themes), *What's new*, and a feedback form that files an issue on GitHub (directly when `VERMICELLI_FEEDBACK_TOKEN` is set).

### For administrators
- System settings: the Vermicelli URL, sign-up, default language, check schedule and Git providers.
- Encrypted backups you can restore on another installation, server logs and an exportable audit log.
- Database migrations (Alembic) run on start; databases from 2.x are adopted without data loss.
- Ready-made files for Docker, Compose, Kubernetes, systemd and nginx in `deploy/`.

### Upgrading from 2.x
- Back up the database first (copy `verdb.db`, or `pg_dump`).
- Pull the new image or code and restart. Migrations run automatically.
- `update.sh` authenticates with an increment's API key (`--apikey`). If a pipeline still passes a username and password, create an increment on the application and put its key in your CI secrets.
- Styles and scripts are served from `static/`; the app no longer loads Tailwind or SweetAlert from a CDN.
