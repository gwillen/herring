# Modernization (2026-10)

Done 2026-10/11 (started on branch `claude-2026-oct`; merged, and work continues on `master` since 2026-11-10): tests, uv/pnpm + Docker, Django 3.2 → 5.2, Python 3.10 → 3.14, all deps current, frontend on esbuild + React 19, security fixes, HTTPS hardening, self-hosted Compose option, /puzzles/ performance fixes. User has set SECRET_KEY on Heroku and moved the app to heroku-26 (2026-10-06).

## Decisions (user, 2026-10-05)

- Production stays on Heroku for now (don't mix a hosting change into this work). User is open to hosting recommendations later.
- Django 5.2 LTS (supported until April 2028; next LTS 6.2 ~April 2027).
- Keep committing the built `bundle.js` / `style.css`; building at deploy time is deferred.
- Security fixes in their own commits, as part of this work.

## Baseline as found (commit 8c31d25, last touched 2025-01)

Checked 2026-10-05 by running the unmodified repo: `docker compose up` (python:3.10.8-alpine, postgres 10.11, redis 4.0.14) worked; deps installed via apk + pip at every container start (~2 min). webpack 4.47 built fine on node 24. No tests existed.

## Tooling as set up

- Python: `pyproject.toml` (`[tool.uv] package = false`, `exclude-newer = "14 days"`), `uv.lock`, `.python-version` (3.14). `requirements.txt` / `runtime.txt` removed (Heroku requires a single package-manager file). `dev` group (honcho, watchdog) is skipped on Heroku (`uv sync --locked --no-default-groups`).
- **Upgrading: run `uv lock --upgrade`** (or `--upgrade-package X`). Raising a lower bound in pyproject only moves that package; uv keeps every other locked version that still satisfies constraints. That's how urllib3 stayed at 1.26.12 (from 2022) through the first upgrade pass until Dependabot flagged it.
- Relative `exclude-newer` checked with uv 0.12.19: lockfile stores `exclude-newer-span = "P14D"` plus a dummy absolute value for older uv; `uv sync --locked` accepts it.
- Docker (dev only): `Dockerfile` bakes the venv into `/opt/venv` (outside the `/opt/project` bind mount), `uv sync --locked --no-build` (no compiler in the image; every dep must have a wheel). `.dockerignore` only admits the manifests. Compose runs as `HERRING_UID`/`HERRING_GID` (default 1000, user also created in the image — without a passwd entry Celery assumed root). Named Postgres volume; Postgres 17 / Redis 7. `SECRET_KEY` is set to a dev-only value in compose.
- Tests: `scripts/test.sh` (compose project `herring-test`, torn down after; Django test runner with `herring.settings_test`: Celery eager, integrations off). `scripts/ui-test.sh` (project `herring-ui`, port 18100; seeds `scripts/ui/seed.py`, drives Chromium via `mcr.microsoft.com/playwright/python` + pip `playwright==` same version; fails on console errors/failed requests).
- Frontend: `herring/puzzles/static-src/build.mjs` (esbuild for `app.js` → `static/bundle.js`; less with `math: 'always'` for `style.less` → `static/style.css`). pnpm settings in `pnpm-workspace.yaml`: `minimumReleaseAge`, `blockExoticSubdeps`, `trustPolicy: no-downgrade`, `allowBuilds: {esbuild: false}` (pnpm 11 errors on unreviewed build scripts; esbuild's binary comes via optional deps anyway).
  - History: with Babel 7 / webpack-cli 3, `trustPolicy` blocked `semver@6.3.1` and `@5.7.2` (2023-07-10 ReDoS-fix backports by an npm CLI maintainer, no provenance). Gone with that tooling; if they reappear, that's why.
- Dev shutdown: watchmedo stops its child with SIGINT by default (Celery warm shutdown → waits for tasks); Procfile.dev passes `--signal SIGTERM` so dev matches prod (`REMAP_SIGTERM=SIGQUIT` → cold). `docker compose stop` ≈ 2s.

## Facts checked (2026-10-05)

- Heroku Python buildpack supports uv since 2025-05; needs `pyproject.toml` + `uv.lock` + `.python-version`, rejects multiple package-manager files. Python 3.10 deprecated there; 3.11–3.14 supported. Stacks: heroku-24 default, heroku-26 supported, heroku-22 deprecated (through 2027-04), heroku-20 EOL.
- Django 5.2 requires PostgreSQL 14+.
- google-api-python-client is in maintenance mode (critical/security fixes only), but Google says to keep using it for APIs without Cloud Client Libraries, which includes Drive.
- SECRET_KEY: came from `django-admin startproject` in the 2015 initial commit (startproject writes a random key into settings.py with a "keep it secret" warning; Django's deployment checklist says to load it from the environment). Impact of it being public was smaller than the commit message cbed0e5 claims: sessions use the DB backend, so the key didn't allow forging logins. It signs the messages cookie, password-reset tokens (which also need the user's password hash), and anything using django.core.signing.
- **Redis over TLS (rediss://, Heroku, self-signed certs):** every client needs its own setting. Herring's own client (`herring.redis_connection.shared_redis`, used by redis_state, the log buffer and the dashboard log viewer): `ssl_cert_reqs=None`. Celery result backend: `CELERY_REDIS_BACKEND_USE_SSL`. RedBeat: `CELERY_REDBEAT_REDIS_USE_SSL` (added 2026-11-11, f79c675; before that RedBeat required a verified cert for rediss and couldn't connect on Heroku, so no scheduled task ran; the fix was confirmed on Heroku by the user 2026-11-10). Celery broker: whatever BROKER_URL/REDIS_URL Heroku has works today (kombu would refuse to start otherwise); not changed. User: some Heroku Redis plans require TLS, others forbid it.
- redis-py 6.4: `ssl_cert_reqs=None` still means `CERT_NONE` (used by `tasks.redis_client()` for `rediss://`).
- celery-redbeat 2.4 warns "will stop falling back to broker_url/broker_transport_options in 2.5.0" even though `CELERY_REDBEAT_REDIS_URL` is set: its `is_key_in_conf` checks `app.conf.keys()`, which doesn't list Django-namespaced custom keys. The value actually used is correct. Re-check before upgrading redbeat to 2.5.
- django-environ `get_value('DEBUG', default=False)` infers bool from the default, so `DEBUG=0` → False. Not a bug.
- Old (`static/style.less` via less.js 2.2.0 in browser) vs new compiled CSS: identical to lessc 2.7.3 output except `.5`/`0.5` (lessc 2.2.0 CLI outputs nothing on node 24). UI screenshots old vs new: pixel-identical except the open Bootstrap dropdown (3.3.2 → 3.4.1).
- store.js v2 (old UI-settings storage) used the plain key with JSON values, so `loadStored('uiSettings')` reads existing settings.

## Fixed along the way (details in commit messages)

- `check_connection_to_messaging` held a worker + Redis mutex forever even when the listener bot doesn't run under Celery.
- `del DISCORD_ANNOUNCER.__target__` (lazy-object-proxy) didn't reset the bot on newer/some builds → replaced by `discordbot.LazyAnnouncer`. `check_spreadsheet_service` tested a proxy `is not None` (always true) → `drive_service()` function.
- Security: SECRET_KEY from env (no default); `/post_discord/` requires `token` = `SECRETS['post-discord-token']`; puzzle update endpoint accepts only answer/note/tags strings; signup secret compared in constant time and refused if unconfigured.
- `LOGIN_REDIRECT_URL = '/'`; profile edit works for users without email.

## Deployment (Heroku)

- Deployed to staging and production by the user (2026-11-10): heroku-26, Postgres 17.10, SECRET_KEY set; the Procfile `release:` step runs migrations on each deploy. Staging has its own bot (three bot apps exist: prod, staging, test).
- `/post_discord/` needs `token` = `SECRETS['post-discord-token']`; user treats it as a scream test.
- RedBeat over rediss fixed by f79c675 (user confirmed 2026-11-10: Discord status correct on Heroku). Before it, no scheduled tasks ran there and the status showed "not connected".

## Open issues / recommendations

- `ALLOWED_HOSTS = ['*']`.
- `tasks.optional_task` monkey-patches `apply_async` on tasks.
- discord.py 2.7 logs "PyNaCl / davey not installed, voice will NOT be supported" (voice channels are off by default).

## Later additions (2026-10-06)

- HTTPS hardening on by default (`HTTPS` env, default true; `HSTS_SECONDS` default 86400); Compose dev and tests turn it off. HSTS includeSubDomains/preload deliberately off (checks silenced in settings).
- Self-hosting: `docker-compose.prod.yml` + `scripts/prod.sh` + `deploy/` (Caddyfile, env template). Tested locally with bundled-db + caddy on localhost (ports 18080/18443). One `down` took the full 10s stop timeout once and didn't reproduce (likely the pre-fix image whose gunicorn control socket failed).
- gunicorn 26 opens a control socket under `$HOME/.gunicorn`; the prod image's user needs a home dir.
- Version: `herring/herring/version.py`, logged at startup by `PuzzlesConfig.ready()`. Not yet shown in the UI.
- Performance: `/puzzles/` query count is constant in hunt size (test_performance).
- Web process never connects to Discord (2026-10-06): status comes from Redis (`puzzles/redis_state.py`: the listener bot's heartbeat only since 2026-11-11 — {at, connected, process}, 30s interval, 90s TTL; the old announcer report task spawned an announcer in every pool process and was removed); channel links wait on `add_user_to_puzzle` via the Celery result backend (REDIS_URL, results only for that task, 10 min expiry); `/post_discord/`, ChatLogHandler and `log_to_discord` queue `post_discord_message` / `post_debug_message`. Not yet tested against a live Discord server.
- **Live-tested 2026-10-07** against the test server ("Herring Test Server For Claude", bot "HerringTestingClaude"; config in `.env`, which Claude doesn't read; user permitted any testing there). Worked: both bots connect only in a Celery worker (none in web); status → Redis → web shows connected; round → category; puzzles → channels with topics + announcements; answer/tags/notes via the web endpoint → channel and announcement posts; channel link (~35 ms round trip, correct channel ID; unknown username → explanatory 404); `post_discord_message` task; web warnings → debug channel via `post_debug_message`. Not testable without a human Discord user: prefix/slash commands, reactions, `on_message` activity tracking, permission overwrites for real members. Slash commands only register after `hb!synctree` (setup_hook doesn't sync the tree).
- `puzzles/management/commands/discord_inspect.py`: read-only dump of the configured server (categories, channels, overwrites count, `--messages N`). Use it to check what the bot did.
- **Logging (2026-10-09):** the Discord debug channel (ChatLogHandler, ERRORS_TO_DISCORD, DISCORD_DEBUG_CHANNEL, log_to_discord, post_debug_message) is gone, replaced by `herring/log_buffer.py`: a handler in every process writes to the Redis stream `herring:logs` (capped by LOG_BUFFER_ENTRIES), and runtime per-logger levels (`herring:log-levels`, JSON) are applied by a background thread in each process (restarted after fork). Viewer: `dashboard` app at `/dashboard/logs/` (staff only). App modules use `logging.getLogger(__name__)`; console handler stays at LOG_LEVEL. Tests use the `herring-test:` keys.
- Slash commands: bot declares `allowed_installs` guild-only and `allowed_contexts` server + bot DM; errors from hybrid commands (on_command_error) and pure app commands (tree.on_error) are answered ephemerally in place and logged; every invocation is logged; `/synctree` allows server owner or Administrator.
- Dev image has git, so the dev stack reports `git describe` of the bind-mounted checkout.
- Gotcha: always bring the dev stack up with `HERRING_PORT=18000` (the user browses it at that port and HOST points there); a bare `docker compose -p herring-claude up` moves it to 8000.
- Channel links still use the old `discordapp.com` domain (redirects to discord.com).
- Dev helpers in `scripts/dev/` (dashboard login, apply a setup plan, save Settings, compare a snapshot with a live server, enrich a test server); see their headers.
- Discord test server: README "Using a test Discord server" (separate bot app; config in `.env`, which Claude must not read). `scripts/test.sh` and `scripts/ui-test.sh` force integrations off regardless of `.env`.

## Redis connection count (measured 2026-12-02)

Staging's Redis plan allows 20 clients and was at 18; one dashboard load failed with "Error 8 connecting ... UNEXPECTED_EOF" (TLS handshake cut off, consistent with the limit). Measured on a local stack (`CLIENT LIST` matched to processes via /proc): each process keeps the connections it has used open, and most Herring processes now use at least one, so the count is set by the number of processes, not by traffic.
- Celery worker parent (with `-E --beat`): 12 connections: broker BRPOP, pidbox and gossip PSUBSCRIBEs, event/heartbeat PUBLISHes, fanout SADDs, RedBeat, log buffer.
- Each Celery child: at least 1 (the log-level refresher thread's GET, every 10 s), up to ~4 after using the broker producer, result backend, redis_state. Children = CPU count unless `--concurrency` is set; Heroku dynos report several CPUs.
- Each gunicorn worker: ~5 (log buffer, redis_state, dashboard logs: three separate pools; broker producer; ping).
- Before Oct 2026 there was no log buffer/refresher, so idle children had no connections: that's most of the increase.
- Nothing uses Celery remote control or task events (no Flower), so `-E`, gossip, mingle, heartbeat and remote control only cost connections. The Discord listener occupies one Celery child indefinitely on Heroku, so concurrency must be ≥ 2.
- Without the log buffer (same stack, handler removed): Celery main 11, children 0 unless they used Redis for something else, web worker 4. So the log buffer added 1 per process that has logged anything (every child, eventually).
- **Changed 2026-12-02:** one shared Redis pool per process for Herring's uses (`herring/redis_connection.py`); `CELERY_WORKER_CONCURRENCY` (env `CELERY_CONCURRENCY`, default 4); remote control off; worker runs `--without-gossip --without-mingle --without-heartbeat` and no `-E`. Measured after: Celery main 5 (broker BRPOP, beat LPUSH, RedBeat, log buffer, one PING), each child 1, web worker 3. Expected on Heroku with W gunicorn workers: about 5 + 4 + 3W (+1 per process for the result backend once Discord links are used).
- **Known corner case (log buffer, 2026-12-02):** feedback loops are designed out (write failures go to stderr via print, a per-thread guard drops records logged during a write, 30 s backoff after a failure). But the write is synchronous and logging holds the handler's lock while it runs, so a Redis that stops *answering* (network partition, overloaded server; refusing or cutting connections fails fast) blocks every thread in the process that logs, including the Discord bot's event loop. Capped since 2026-12-02 by 5 s connect/command timeouts on the shared client (`herring/redis_connection.py`); before that, unbounded. If it ever matters: move the Redis write to a background thread (stdlib QueueHandler/QueueListener; costs: queued records lost if the process dies, needs a bounded queue and a restart after fork).
- **Confirmed on staging (user, 2026-12-02):** worker reports `concurrency: 4 (prefork)`; Redis clients went from 18 to 12 (limit 20). 12 matches 5 + 4 + 3 for one web worker; expect it to creep up a little as Discord links get used (result backend: about +1 per process that sends or waits on a link).
- Measuring: scratch scripts (port→pid from /proc in the container, matched to `CLIENT LIST`) aren't in the repo; recreate them if needed.

## Host problem: Docker can't run the stacks (found 2026-11-16)

On the dev machine, Ubuntu kernels 7.0.0-41 and later (here 7.0.0-42; 7.0.0-43 reportedly the same) with Ubuntu's `kernel.apparmor_restrict_unprivileged_unconfined=1` label container processes `docker-default//&unconfined`. The docker-default profile only allows signals to peer `docker-default`, so processes in a container can't signal each other (`kill` → Permission denied; kernel log: `apparmor="DENIED" operation="signal" ... peer="docker-default//&unconfined"`). The postgres image's `gosu` then spins at 100% CPU with no output, so every compose stack fails with "postgres is unhealthy". The previous boot (7.0.0-30) logged the stacking but didn't deny; reports say 7.0.0-34/-38 are fine.
- Upstream: Ubuntu https://bugs.launchpad.net/bugs/2172640 (Confirmed, unfixed as of 2026-11-16); moby https://github.com/moby/moby/issues/54099 (open; Docker 29.10.0 still affected); containerd fix PR 14487 merged 2026-11-16 (doesn't apply to Docker's profile).
- Repro: `docker run --rm postgres:17-alpine sh -c 'sleep 30 & kill $!; echo kill-exit=$?'` (1 = broken, 0 = OK).
- 2026-11-16: the user set `kernel.apparmor_restrict_unprivileged_unconfined=0` temporarily while deciding what to do (other options: boot 7.0.0-38, or add the stacked peer to the profile). If the stacks fail with "postgres is unhealthy" again, check this first.
