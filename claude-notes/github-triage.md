# GitHub issues and PRs triage (2026-11-17)

All 55 open issues and 7 open PRs on gwillen/herring, read in full 2026-11-17 and checked against the code where noted. Re-check before acting; things change.

## Quick fixes (all done 2026-11-17 on claude-2026-nov, except #104)

Done: #102 escape Markdown/mentions in bot posts; #41 hb!who hides solved; #100 ✋ on update announcements; #98 topic follows link changes (hand-edited topics left alone, link posted instead); #97 team name / hunt site / menu notes as dashboard settings; #73 Unsolved saved; #34 + PR #95 round collapse saved, new puzzles expand a round; #103 tag quick filters (over tags; a status field is redesign); #88 direct sheet links; #93 solve counts; #69 Activity hint and tooltips; #67 compact mode; #40 favicon. Also the security lock upgrade (Dependabot #105/#107/#108/#109).

Left on purpose: #104 (open all links in one click). The user wants to do it separately to check popup blocking across the browsers the team uses.

## Redesign input (schema / architecture; see roadmap.md)

Already covered by roadmap.md: rename/move/delete safely with ID-based channels (#36, #39, #42, #25, #82 comments), drafts and scraper-fed entry (#89; also suggests a prefilled-entry link as a lighter option), more document types per puzzle (#51), solve timestamps (#92, also unlock/entry time and graphs).

New requirements from the issues:
- Puzzle kinds/flags: backsolve (#37); placeholder for a not-yet-unlocked puzzle, later merged/moved (#38); "not a puzzle" entries with channel+sheet that take no answer and don't block round auto-collapse (#50); objects with no name/round yet, e.g. physical items (#82); auto-create a placeholder meta per round (#82).
- Answers: several answers per puzzle, expected count inherited from round, not "solved" until all are in; record guesses (#84). One title with several copies/URLs, each with its own answer (#85).
- Status: puzzle status field (new / progress / stuck / ...) (#74); per-person puzzle status ("looked at", "working on", "done with") and czar update tools (#75); priority settable by the czar, sort by priority/activity (#43); hints available flag and hint-request tracking (#86); filters on all of these, with the set of statuses editable live (#103).
- Rounds as puzzle-like objects: notes, sheet, chat (#43). Meta-feeding relationships and a group-by-meta view; collapse modes (all / keep metas / keep unsolved) (#43).
- Activity/presence: one model of "who is working on what" (channel members, voice, recent typing, sheet edits), shown centrally (#52, #41, #70).
- Robustness: bulk creation lost sheets and channels (#24); sheet creation failure left no channel either, needs a known state and manual retry, and careful rate-limit handling, not blind retries (#65); out-of-channels handling (#44); archive a solved puzzle, kicking members without deleting (#83). Voice-channel issues (#68, #70, #28) are moot while per-puzzle voice is off.
- Per-user data: keyword subscriptions (#101, PR #81; PR adds UserProfile.subscriptions, its migrations 0016/0017 conflict with current ones), role schedules (#45), signups for events/interactions (#48), self-assignable roles e.g. "MIT/Boston knowledge" (#22; Discord onboarding prompts may cover it).
- Bot process management (#32, #47): partly addressed in Oct 2026 (Discord log channel gone, LazyAnnouncer, listener heartbeat); the Redis mutex in `check_connection_to_messaging` and `do_in_loop` (20 s timeout vs 10 s mutex) remain.
- Not schema: mirror the hunt site (#46); old "stuff to fix" Google Docs from 2015/2018/2020/2021 (#53) are a possible further requirements source.

## Proposed GitHub updates (each needs the user's OK)

The user merged the 2026-11 work to master and deployed it to staging (2026-12-02).
- **Closed as completed 2026-12-02** (with the user's OK): #99, #96, #49, #73, #88, #40; then #93 (user: "unlocked" = total), #33, #94, #23; #98 after the user retested it on staging; PRs #95 and #97 closed with "Done in <sha>" comments.
- User tested on staging (2026-12-02): #102, #41, #100 work (not closed yet: user didn't say to). #98 had a bug (blank links stored as NULL), fixed in the next commit; needs a retest.
- Closed 2026-12-02 after the user's staging test: #102, #41, #100.
- #34: expand all / collapse all added 2026-12-02; issue stays open for marking rounds "not important" so they collapse by default for everyone (who may mark them is undecided: anyone, admins, puzzle czars). See roadmap.md. #67: user will adjust compact mode later; column headings now stay visible. #103, #69: left alone for now.
- Close as done earlier: #33 (Discord log channel removed, 2026-10); #94 (Procfile.dev `--no-restart-on-command-exit`); #23 (done per Zahariel, 2024).
- Close as obsolete: #16 (README rewritten), #26 (README and dashboard give the invite link); probably #28, #68, #70 (per-puzzle voice channels off).
- PRs: #97 and #95, superseded by the fixes above (credit dgulotta); #81 keep as reference or close pointing at #101.
- Dependabot #105, #107, #108, #109: superseded by the lock upgrade (29f801b), but Dependabot won't close them while the graph is stale (see below); closing them by hand is safe.
- #53: link this triage, or extract the docs if the user wants.

## Dependabot: stale dependency graph (found 2026-12-03)

The four Dependabot PRs (#105, #107, #108, #109) and 23 alerts stayed open after master got the fixed versions (aiohttp 3.14.5, certifi 2026.10.23, pyasn1 0.6.5, opentelemetry-api 1.45.2; first merged ~2026-11-20, again 2026-12-02). Cause: GitHub's dependency graph for master (`/dependency-graph/sbom`, generated fresh) exactly matches `uv.lock` at 6183c81 (2026-10-06) and hasn't picked up any later lockfile; Dependabot alerts come from that graph. `uv.lock` format and pyproject are unchanged since then; the graph lists uv.lock as parseable. Dependabot itself kept running (opened PRs 10-20, 11-03, 11-14), but didn't react to the user's `@dependabot rebase` on #105 (2026-12-03 01:49Z). Alerts and security updates are enabled and not paused. Why the graph stopped isn't visible from the API; next steps need the GitHub UI (Insights → Dependency graph; Dependabot job logs at /network/updates) or GitHub support.
- **Fix (user, 2026-12-03):** turning the dependency graph off and on in Settings → Code security made GitHub rebuild it; the SBOM then showed the current versions within minutes. Dependabot closed #108 and #109 itself ("up-to-date now"); the user closed #105 (Dependabot replied it won't propose aiohttp 3.14.4 again, which is harmless); #107 (certifi) was rebasing. Alerts hadn't been re-evaluated yet at the time. If the graph goes stale again (alerts/PRs not closing after a lock upgrade reaches master), compare `/dependency-graph/sbom` with uv.lock and toggle the graph again.

## Dependabot alerts (24 open, 2026-11-17)

- certifi (critical): bundle trusts emSign roots with compromised intermediate keys; used by requests (Google APIs). Update soon.
- aiohttp (many high/medium): nearly all server-side; Herring uses aiohttp only as a client (discord.py, one ClientSession to Discord). Low practical risk.
- pyasn1 (high): quadratic-time decoding DoS; only parses Google auth material. Low.
- opentelemetry-api (medium): trace header parsing DoS; pulled in by google-api-core, Herring doesn't parse inbound trace headers. Negligible.
- Fixed versions (aiohttp 3.14.4, certifi 2026.10.18, pyasn1 0.6.5, opentelemetry-api 1.45.2) are all past the 14-day `exclude-newer`; `uv lock --upgrade-package` each, then deploy.
