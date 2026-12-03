# Herring

Herring is a web application for a puzzlehunt team's progress tracking and task management. It uses Django and React. It is inspired by the older puzzlehunt management tool `tsar`.

Members of teams Metropolitan Rage Warehouse and Death and Mayhem have contributed to Herring development!

## Local dev setup

First, when running as Metropolitan Rage Warehouse, get the file of stuff we can't commit to GitHub by downloading it from the pinned entry in https://ireproof.slack.com/messages/tech/. Save it as `.env` in this directory.

Now, you have a choice. If you have Docker (with Docker Compose) installed, or are comfortable installing it, see the [With Docker Compose](#user-content-with-docker-compose) section below. This frees you from having to manually manage database servers, worker processes, or Python virtual environments.

The alternative is to install the necessary software directly on your computer. If you choose this option, see the [Manually](#user-content-manually) section below.

Python dependencies are managed with [uv](https://docs.astral.sh/uv/) (`pyproject.toml`, `uv.lock`, and `.python-version` for the Python version). The frontend's are managed with [pnpm](https://pnpm.io/) (`herring/puzzles/static-src/package.json` and `pnpm-lock.yaml`). Heroku installs from `uv.lock` directly.

### With Docker Compose

Run `docker compose up --build` to build the image and start everything. When finished, run `docker compose stop` to stop running processes, or `docker compose down` to both stop and delete containers. The database lives in a named volume, so it survives `down`; `docker compose down --volumes` deletes it too.

The website will be accessible at http://localhost:8000, with an `admin` / `admin` superuser. To use another port, set `HERRING_PORT` (e.g. `HERRING_PORT=8001 docker compose up`). The container runs as UID/GID 1000 by default, so that files it creates in your checkout are owned by you; if your IDs differ, set `HERRING_UID` and `HERRING_GID`.

Python dependencies are baked into the image, so after changing `pyproject.toml` or `uv.lock`, rebuild with `docker compose build` (or `up --build`).

To run anything in the Python environment, use `docker compose exec project <command>`. For example, you can:
* open a Django-enabled Python REPL: `docker compose exec project herring/manage.py shell`
* create new database migration files: `docker compose exec project herring/manage.py makemigrations`
* inspect Celery workers: `docker compose exec project celery --app=herring --workdir=herring inspect stats`
* open a shell to run arbitrary commands: `docker compose exec project sh`

### Using a test Discord server

To run the Discord integration locally, use a **separate bot application** (not the production bot, whose token would connect a second copy of it to every server it's in):

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an application, and under **Bot** enable the **Server Members** and **Message Content** privileged intents.
2. Invite it to your test server with `https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=bot+applications.commands&permissions=8` (8 = Administrator, as in production).
3. In the test server, create a text channel named `puzzle-announcements` (or set `DISCORD_ANNOUNCEMENTS`).
4. Add to `.env`:
   ```
   ACTIVATE_DISCORD=1
   SECRETS={"discord-bot-token":"<the test bot's token>","magic-secret":"<anything>"}
   HOST=http://<the address you browse the dev site at, e.g. 192.168.1.5:8000>/
   ```
   `HOST` is used for links the bot writes into Discord (channel topics); it can't be detected automatically, because those are written by the Celery worker, not in response to a browser request.

Slash commands are registered with Discord automatically when the listener bot starts, if they changed since the last time (a fingerprint is kept in Redis); an administrator can force it with `/synctree`. `python herring/manage.py discord_inspect` shows the server's channels and the slash commands Discord currently has registered.

   Then, in the admin dashboard's **Settings** page, choose the test server as the current hunt's server.

`docker compose up` then runs the listener bot inside a Celery worker (or as the separate `discordbot` process, with `ENABLE_STANDALONE_DISCORD=1`). The test scripts keep Discord off regardless of `.env`.

### Admin dashboard and logs

Staff users (e.g. the `admin` superuser) get an "Admin dashboard" link in the menu, at `/dashboard/`. It shows the running version and integration status, and a log viewer: every process (web, Celery workers, Discord bot) writes its log records into a capped Redis stream (`LOG_BUFFER_ENTRIES`, default 20000 entries), which the viewer filters by level, logger, process and text, with a live tail. The capture levels per logger (down to DEBUG) are set on that page and take effect in every process within about 10 seconds. The console log stays at `LOG_LEVEL` (default INFO). `LOG_BUFFER=0` turns the capture off completely: no process writes logs to Redis or opens a Redis connection for it, runtime log levels aren't applied, and the Logs page says it's off.

On Heroku, the Redis plan's memory limit bounds the buffer: 20000 entries is roughly 5–10 MB, more with long tracebacks. Lower `LOG_BUFFER_ENTRIES` for a small plan.

### Settings: environment vs. dashboard

Deployment settings (database and Redis URLs, secrets, `HOST`, ...) come from the environment or `.env`. The things admins change during the year are on the admin dashboard's **Settings** page instead, take effect within seconds in every process, and have a change history:

* the current hunt ID, and the current hunt's Discord server (chosen from the servers the bot is in; with none set, Herring does nothing in Discord);
* Discord and Google Sheets on/off. `ACTIVATE_DISCORD` and `ACTIVATE_GAPPS` stay as hard switches: when one is `0`, that integration is off whatever the dashboard says (and its background jobs aren't even scheduled);
* the categories `cleanup_channels` must never touch.

`DISCORD_GUILD`, `HUNT_ID` and `DISCORD_PROTECTED_CATEGORIES` in the environment are only copied in once, by the migration that created these settings; changing them later has no effect.

### Dev helper scripts

`scripts/dev/` has small helpers for the dev stack (each explains itself at the top): logging into the dashboard, applying a server-setup plan, saving Settings, comparing a saved server snapshot with a live server, and giving a test server Community/onboarding/emoji/sticker/AutoMod so it can serve as a setup source.

### Running the tests

`scripts/test.sh` runs the test suite in Docker. It uses a separate Compose project (`herring-test`) with its own database, so it doesn't interfere with a running dev stack, and it cleans up after itself. Arguments are passed to `manage.py test`, e.g. `scripts/test.sh puzzles.tests.test_views`.

Without Docker: `cd herring && uv run python manage.py test --settings=herring.settings_test`, with `DATABASE_URL` pointing at a Postgres server where you can create databases.

### Frontend

The React frontend lives in `herring/puzzles/static-src`. Its build (`build.mjs`, using esbuild and less) writes `herring/puzzles/static/bundle.js` and `herring/puzzles/static/style.css` (from `style.less`); both are committed. The frontend is built outside Docker:

```
cd herring/puzzles/static-src
pnpm install
pnpm watch      # or `pnpm build` for a one-off build
pnpm test       # unit tests of the pure frontend logic (node --test, no extra dependencies)
```

`scripts/ui-test.sh` is a browser smoke test: it starts a throwaway stack (Compose project `herring-ui`, port 18100), seeds sample puzzles, and drives the UI in headless Chromium (Playwright's Docker image), with two tabs to check the solve notifications. It fails on browser console errors, failed requests, or failed checks. Screenshots go to `ui-test-output/`.

Solve notifications are per-browser settings on the puzzle page ("When a puzzle is solved:"): a popup in the middle of the page, in the corner, or none; the applause sound; and browser notifications. With several Herring tabs open, only one of them plays the sound and shows the browser notification, and dismissing the popup in one tab dismisses it in all of them.

### Manually

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), [pnpm](https://pnpm.io/installation), Postgres, and Redis (e.g. `brew install uv pnpm postgresql redis`, or on Ubuntu, `apt-get install postgresql redis-server` plus the uv and pnpm installers).

Herring requires a `SECRET_KEY` setting, from the environment or `.env` (see `.env.example`). Generate one with `python3 -c 'import secrets; print(secrets.token_urlsafe(50))'` and add a `SECRET_KEY=...` line to `.env`. Also add `HTTPS=0`: by default Herring redirects to https and only sends cookies over https, which breaks logging in over plain http. (Docker Compose sets both of these itself.)

Install the Python dependencies (uv downloads the right Python version if needed, and creates `.venv`):

`uv sync`

Then either prefix commands with `uv run` (as below), or `source .venv/bin/activate` first.

Install the frontend dependencies:

`cd herring/puzzles/static-src && pnpm install && cd ../../../`

Set up your database:

(On Ubuntu before doing the next step: `sudo -u postgres createuser --createdb [your current username, under which you will be running herring]`)

`createdb herringdb`

Run:

`cd herring && uv run python manage.py migrate`

(OR, instead of createdb and migrate, you can restore from a prod backup. This is messy. If your prodbackup is named asdf.dump, do the following (NOTE: this is dangerous if your dump does not contain a specified database name, as it will overwrite the 'postgres' database!)

`sudo -u postgres pg_restore --no-owner --role=postgres -d postgres -Cc asdf.dump`
`sudo -u postgres psql -d postgres -c 'ALTER DATABASE whateverprodcalledit RENAME TO herringdb'`
`sudo -u postgres psql -d postgres -c 'ALTER USER myusername WITH SUPERUSER'`

Uh, obviously that last line should not be required. ?!

`uv run python manage.py runserver`

And in a second shell:

`uv run python manage.py collectstatic --noinput --clear --link`

`cd herring/puzzles/static-src && pnpm watch`

You can then view the website at `localhost:8000`.

Create a superuser so you can log into `localhost:8000/admin/` and make rounds and puzzles:

`uv run python manage.py createsuperuser`

To use the Discord and Google Drive integrations, you need to be running a worker process, so run this in yet another shell (from the top-level directory):

`uv run celery --workdir=herring --app=herring worker --beat --without-gossip --without-mingle --without-heartbeat`

## Deploying to Heroku

Each deploy runs `python herring/manage.py migrate` first (the `release` line in the `Procfile`); if that fails, the new release doesn't go live. To run it by hand: `heroku run -a $HERRING_HEROKU_APP python herring/manage.py migrate`. The admin dashboard's home page warns about unapplied migrations.

Heroku's Python buildpack installs from `uv.lock` (`uv sync --locked --no-default-groups`, so the `dev` group is skipped) using the Python version in `.python-version`, and runs `collectstatic` itself. The `Procfile` defines the `web` and `worker` processes. The worker runs `CELERY_CONCURRENCY` child processes (default 4; one is taken by the Discord listener). Each Herring process keeps a few Redis connections open, so the count grows with the number of processes; on a small Redis plan (e.g. 20 clients), keep web and worker process counts modest.

Required configuration (config vars):
* `SECRET_KEY`: required; the app refuses to start without it.
* `SECRETS`: JSON object (see `.env.example`). The `/post_discord/` endpoint for scripts only works if it contains a `post-discord-token`, which callers must send as the `token` POST field.

Requirements of the current dependency versions:
* A supported stack: heroku-24 (the default) or heroku-26. heroku-22 is deprecated (supported through April 2027); heroku-20 is end-of-life. (Checked 2026-10.)
* Django 5.2 needs PostgreSQL 14 or newer.

Check them with (set the app name first):

```
HERRING_HEROKU_APP=rage-herring-staging
heroku stack -a $HERRING_HEROKU_APP
heroku pg:info -a $HERRING_HEROKU_APP
heroku buildpacks -a $HERRING_HEROKU_APP
heroku config -a $HERRING_HEROKU_APP | cut -d: -f1   # config var names only
```

## Self-hosting with Docker Compose

An alternative to Heroku: `docker-compose.prod.yml` runs Herring on any host with Docker (e.g. an EC2 or Lightsail instance). It builds the `prod` target of the `Dockerfile` (code and static files baked in, gunicorn as a non-root user) and runs:

* `migrate`: applies migrations, then exits; the others wait for it.
* `web`: gunicorn (`WEB_CONCURRENCY` workers, default 4).
* `worker`: Celery worker with beat (and the Discord listener, unless it runs standalone).

Optional parts are Compose profiles, chosen with `COMPOSE_PROFILES` in `.env.prod`:

* `bundled-db`: Postgres 17 and Redis on the same host, in named volumes. Leave it out to use managed services (e.g. RDS and ElastiCache) via `DATABASE_URL` and `REDIS_URL`.
* `caddy`: HTTPS via Caddy, with automatic Let's Encrypt certificates for `HERRING_DOMAIN`; needs DNS pointing at the host and ports 80/443 open. Leave it out if a load balancer terminates TLS (point it at the web port, `HERRING_WEB_PORT`, and have it set `X-Forwarded-Proto`).
* `discordbot`: the Discord listener in its own container (with `ENABLE_STANDALONE_DISCORD=1`).

Setup:

```
cp deploy/env.prod.example .env.prod      # then edit it
scripts/prod.sh up -d --build
scripts/prod.sh exec web python herring/manage.py createsuperuser
```

`scripts/prod.sh` passes its arguments to `docker compose` with the right files, and stamps the image with this checkout's `git describe` (logged at startup). To deploy a new version: `git pull && scripts/prod.sh up -d --build`. Other useful commands: `scripts/prod.sh logs -f worker`, `scripts/prod.sh ps`.

With `bundled-db`, back up the database yourself, e.g. `scripts/prod.sh exec -T postgres pg_dump -U herring -Fc herring > herring-$(date +%F).dump`. To move data over from Heroku, restore a Heroku backup (`heroku pg:backups:download`) into it with `pg_restore`.

## License

This software is licensed under the [MIT License (Expat)](https://www.debian.org/legal/licenses/mit).
