# Roadmap: data model redesign and admin features (planning; ON HOLD)

Status (2026-10-06): user asked to hold off on design/implementation while they describe more existing problems. Collect requirements here; don't start until they say so.

## Findings about the current model (verified in code, 2026-10-06)

- Discord channel identity = channel **name** = `Puzzle.slug`, everywhere in `discordbot.py` (joins, reactions, `on_message` activity, `hb!answer`/`tag`/`note`, `who`, `cleanup_channels`, `get_channel_pair`). No channel IDs are stored.
- `Puzzle.slug` is an AutoSlugField fixed at creation, and includes the round prefix (`r4-anagrams`, `r2m-...` for metas), so moving a puzzle between rounds or renaming it leaves slug/channel/category out of sync.
- `ChannelParticipation.channel_puzzle` is a FK to Puzzle with `to_field='slug'` (db column `channel_name`).
- `Round.discord_categories` is a comma-separated string of category IDs (a round can need several categories: 50 channels per category, `PUZZLES_PER_CATEGORY = 20`).
- `Puzzle.sheet_id` holds the Google Sheet; sheet titles include the round prefix at creation and are never updated.
- Each puzzle has exactly one round (`Puzzle.parent` FK).
- `hunt_id` is an int column on Round and Puzzle, defaulting to `settings.HERRING_HUNT_ID` (env `HUNT_ID`); the UI and bot only ever show that one hunt.
- `Puzzle.slack_channel_id` exists and is unused (Slack era).

## Requirements from the user (2026-10-06)

- Puzzles may be in multiple rounds, in no obvious round, or in nested/overlapping rounds; teams change their minds about what's a round vs. a puzzle and need to reassign existing Discord channels and Google Sheets.
- Renaming / moving puzzles must be safe (currently avoided for fear of breaking Discord).
- Drafts: anyone (or automation) can propose puzzles; admins approve. Automated creation of puzzle entries.
- An editing UI better than the Django admin.
- **Hunts:** usually one Discord server per hunt (required for large hunts by channel limits; minor hunts sometimes share). Currently switching hunt/server is a yearly manual change of `HUNT_ID` / `DISCORD_GUILD` config. Want: the bot handles multiple servers at once; probably a "primary hunt" that decides how it answers DMs. Everything must **default to the current active hunt** (many users aren't tech-savvy).
- The site should allow working with old hunts, but it must be hard to do by accident; solving the current hunt stays the simple default path.
- Move configuration from environment variables into in-app admin settings where sensible.
- General cleanup of historical baggage, e.g. the bot predates Discord's modern interaction model (slash commands, components) and is only partly updated.

## More requirements from the user (2026-10-06, second batch)

- **Log in with Discord** (OAuth) to link accounts, instead of typing a Discord username into the profile. User unsure it's worth it.
  - Thought: it would also let us store the Discord *user ID* (stable) instead of a username. The current code splits usernames on `#`, from before Discord dropped discriminators, and usernames can change. Scope `identify` is enough.
- **Discord admin panel in the web app:** channel cleanup; setting up a new hunt's server: roles (copied from last year's server), onboarding, the fixed non-puzzle channels (general/social, copied from last year). Server templates exist but are missing things and awkward.
  - Checked 2026-10-06: Discord's current guild docs no longer list a Create Guild endpoint (bots apparently can't create servers any more), so server creation stays manual. Modify Guild Onboarding (`PUT /guilds/{id}/onboarding`) exists, needs MANAGE_GUILD + MANAGE_ROLES; when enabled, Discord requires ≥7 default channels, ≥5 of them writable by @everyone. Roles, channels, categories and permission overwrites can all be copied via the API ("clone from last hunt's server").
- **Google Drive visibility:** sheets are owned by a service ("bot/role") account in one shared folder. Occasionally things go wrong (an Android Sheets bug once removed sheets from the folder), and there's no web UI for the service account's Drive, only the API. Want: how many objects it owns, whether they're all in the right folder, and where the others are. (Drive API `files.list` on the service account can answer this.)
- **Google Forms and Groups:** each year a Form goes out to find who's on the team; a new Google Group per hunt year gets created, populated from the form results, and given access to the Drive folder. Steps get forgotten. Want automation, or at least one place in the app showing the state of it all.
  - Answered (2026-10-07): they're consumer googlegroups.com groups, which have no public API (as far as known), so group creation and population stay manual, with guidance and status in the app (like Discord server creation). Forms API can read responses; Drive API can share the folder with a group.
- **Bulk operations must be safe and reviewable.** The user is afraid to run `cleanup_channels` (opaque; deleted channels lose their history forever; suspects it has bugs, though it hasn't deleted anything regrettable yet). For cleanup, reconcile, and other bulk Discord/Drive operations, want an admin UI that:
  - builds and shows the list of operations,
  - lets an admin select some or all,
  - **performs exactly what was previewed** (not dry-run-then-recompute, which is how `cleanup_channels` works now).
  - Caveat from the user: operations don't necessarily commute or work independently; handle ordering/dependencies.
  - Design thoughts: store a plan as DB rows (op, target IDs, preconditions captured at planning time, e.g. channel's last_message_id); applying an op re-checks its preconditions and refuses if the world changed (stale plan); ops declare dependencies (e.g. create category before moving channels into it), selecting an op pulls in its dependencies, execution in dependency order; every applied op goes into an audit log. Prefer archiving (move to an archive category, read-only, after exporting history) over deleting.
- **Log Discord activity:** the bot records messages and other events (edits, deletions, channel changes) to the database, as protection if anything goes wrong on Discord, and so recent chat could be shown lightly on the site.
  - Thoughts: needs the Message Content intent (already used); history of existing channels can be backfilled; attachment URLs are signed and expire, so keeping attachments means downloading them; team members should be told messages are logged. Size is likely modest (order of 100k messages per hunt), but Heroku Essential-0's 1 GB cap would matter. Pairs with "archive before delete" above.

## More notes from the user (2026-10-07)

- Per-puzzle voice channels are no longer created (CREATE_DISCORD_VOICE_CHANNELS off); the team uses a few fixed, pre-created voice channels. Voice-channel issues in cleanup are moot unless that changes.
- Settings like the announcements/debug channel names (env `DISCORD_ANNOUNCEMENTS` / `DISCORD_DEBUG_CHANNEL`, which must exist in the server) should be configurable in the web UI, should **fail gracefully** if missing, and an admin area should **show configuration problems** as notices.

## More notes from the user (2026-10-08)

- **Puzzle resources beyond Sheets:** let people request a Google Doc or Drawing (etc.) for a puzzle, optionally making it the puzzle's "main" document (the sheet stays available). Implies a list of resources per puzzle (type, external ID, which is main), channel topics regenerated when the set changes (topic edits are rate-limited by Discord: about 2 per 10 minutes per channel), and multiple icons per puzzle in the web UI. Today the topic always links `/s/<puzzle id>`, which explains when there's no sheet.

## Slash command registration (researched 2026-10-08)

- Discord docs: 200 application command *creates* per day per guild; bulk overwrite only counts commands that don't already exist, so re-syncing an unchanged set is cheap. Guild commands update instantly; global commands work in every server the bot is in, and in DMs (with a mutual server); guild commands don't work in DMs. The same name can exist both globally and per guild (risk of duplicates).
- What was going on (2026-10-08, verified in discord.py 2.7 source): `add_cog(cog, guilds=[...])` only scopes the cog's *pure* `app_commands` (`__cog_app_commands__`); hybrid commands are registered by `Bot.add_command`, which calls `tree.add_command(command.app_command)` with no guild, so they're always global unless the command itself has guild_ids. Hence `/join` (pure app command) was per-server and every other slash command global, despite `GUILD_COMMANDS_FOR_TESTING = True`. The user also saw global changes take effect immediately on sync; current Discord docs no longer state a propagation delay for global commands.
- **Done (2026-10-08):** all slash commands global (`GUILD_COMMANDS_FOR_TESTING` removed); `/join` looks the member up in the hunt's server, so it works from DMs; channel-specific commands (answer, tag, untag, note, leave, part) marked `commands.guild_only()` so they don't appear in DMs; `sync_app_commands` runs from the listener's `setup_hook`, syncing only when the fingerprint (sha256 of the tree's `to_dict` payloads) differs from the one in Redis (`herring:app-commands-fingerprint:<application id>`), and also clears `DISCORD_GUILD`'s per-server commands (the old per-server `/join`); `/synctree` forces it, administrators only, server-only. Verified live: first start synced 12 global commands and left none per-server; later restarts logged "unchanged; not syncing".
- Still to do with the multi-server redesign: clearing leftover per-server commands only covers `DISCORD_GUILD`.

## Dashboard settings (done 2026-11-11)

- `puzzles.SiteSettings` (single row) + `SiteSettingChange` history; read via `puzzles.site_settings` (5 s cache; from async code via a reader thread that closes its DB connection after each read; tests use cache 0). Holds: discord_enabled, gapps_enabled (effective = env hard switch AND flag), discord_guild_id, hunt_id, protected_category_ids. Migration 0017 seeded them from DISCORD_GUILD / HUNT_ID / DISCORD_PROTECTED_CATEGORIES; those env vars are initial values only now.
- Bots look up the current guild per use (properties), so switching servers needs no restart (verified live). Switching Discord off: commands reply "switched off", events ignored, each bot's `close_when_disabled` watcher disconnects it within ~5 s (verified: ~3 s); the listener supervisor stops and the 60 s beat restarts it when back on (verified: 64 s).
- (2026-11-17, #97) Also: team name (page header), hunt site URL (menu link; blank hides it), menu notes (lines at the bottom of the menu), via `puzzles.context_processors.site`; defaults are the old hardcoded text. With a Hunt model, the hunt site URL (and maybe team name) belongs on the hunt.
- Not yet in the dashboard (user: change rarely): announcements channel name, debug/other env settings. Multi-server bot is the next step toward the hunt redesign; this "current server" setting then only governs DMs and website links.

## New hunt server setup (started 2026-11-09; user's current priority)

Goal: user creates the new year's Discord server by hand; Herring does everything else, copying last year's server.
- **Step 1, done (1444b4a):** dashboard "Discord servers" page: servers the bot is in (marks DISCORD_GUILD), invite link, "Take snapshot" → `dashboard.models.DiscordServerSnapshot` (raw JSON per section from `dashboard/discord_api.py` SNAPSHOT_SECTIONS; refused sections in `errors`). REST only, no gateway. Live-tested on the test server.
- **Steps 2–3, built (2026-11-10):** `dashboard/setup_plan.py` (pure planner), `setup_flow.py` (snapshot target, usage gate, save plan), `setup_apply.py` (Celery executor), plan page with dependency-aware checkboxes. Live-tested: applied last year's template (imported via its discord.new link) onto the test server; all but role ordering applied.
- **Discord behaviors learned live (2026-11-10):**
  - discord.py sends `json=None` as a literal `null` body; Discord's front end rejects GET/DELETE with a body ("malformed or illegal request", plus Cloudflare 502s). Only pass a body when there is one.
  - New roles all get position 1 (no renumbering). The bot can only set positions below its own role's *number*, so arranging N roles needs a human to drag the bot's role to the top once (renumbers everything). Check and plan notice say so.
  - Community: PATCH guild with features+COMMUNITY, rules_channel_id, public_updates_channel_id, verification_level ≥1, explicit_content_filter 2 works; Discord adds NEWS, and creates an AutoMod rule "Block Mention Spam" by itself.
  - Onboarding PUT requires `id` on prompts (and options); any made-up snowflake works, Discord assigns its own.
  - Creates that find the object already there are marked `existing` and adopted (their ID used by later steps).
  - (2026-11-10, real copy) Discord's API listed an invisible experimental channel "server-hub" in last year's server, of a type Create Guild Channel rejects ("type: Value must be one of (0, 2, 4, 5, 6, 13, 14, 15, 16, 21)"; 6 and 21 are undocumented). Reddit posts about it were under a day old. Since then the planner leaves any create/update/delete on a channel whose type isn't a documented guild type (`KNOWN_CHANNEL_TYPES`) unticked, with the reason in its description.
- **Real 2027 server set up (2026-11-10)** by the user from production's dashboard, copying last year's production server: everything worked first time except #server-hub (above); role order needed the usual manual drag + re-apply.
- Test server "Herring Test Server For Claude" now holds last year's layout (from the template) plus Community, welcome screen, onboarding, an emoji, a sticker and an AutoMod rule (snapshot 4 in the dev DB): the "rich source" for an end-to-end copy into a second test server.
- **End-to-end test passed (2026-11-10):** copied the enriched test server (snapshot 4) into a second, brand-new test server ("Herring Test of New Creation Server", 1569759894494773288): 84 applied, 'Block Mention Spam' existing (Community made it), role order waiting on the manual drag. A by-name comparison of source vs result matched: all 50 channels (category, topic, role overwrites), order, Community/rules/updates/system channels, onboarding (options' channels, roles, emoji), welcome screen, AutoMod (exempt roles, alert channel), emojis, stickers, role names.
  - Role positions on the first test server: bot role 2, all 23 others tied at 1 — Discord shows the bot role on top by tie-break, which is why the user saw it "at the top". **Confirmed 2026-11-10:** reordering any roles in the Discord client (the user moved unrelated roles, leaving the bot's on top) renumbers all roles distinctly (bot became 24 of 25); re-applying role.order then worked, and the result matched last year's order from the template. So the procedure is: apply the plan, drag any role in Server Settings → Roles, re-apply "Arrange the roles". (Source snapshot 4 has tied role positions, an artifact of building it via the API; real servers that people have arranged have distinct positions.)
- **Step 2, original notes:** "copy structure" plan: diff a source snapshot (last year) against a fresh snapshot of the target server → list of operations with stored payloads, preconditions, dependencies; source→target ID mapping (roles, channels) for overwrites and onboarding; exclude last year's puzzle categories/channels.
- **Step 3:** review/apply page: select operations (dependencies pulled in), apply exactly as stored in dependency order in a Celery task, re-check preconditions against live state, record per-op results (created IDs) in an audit log.
- **Decisions (user, 2026-11-10):**
  - Copy: roles; non-puzzle categories/channels with permissions/settings; Community, rules channel, onboarding, welcome screen; **emojis, stickers, AutoMod rules** (probably few or none of the latter). Not copied: icon (a designer makes one later), members, messages, invites, webhooks.
  - Server name for this year: **"You Are Being Rage Limited"** (the new team name); set it as part of setup.
  - The team traditionally renames the default "Text Channels" category to "General Stuff" (which keeps #general).
  - **Safety gate:** setup refuses by default on a server that looks used: older than 1 month, or more than 5 non-bot members, or more than 50 messages ever from non-bot users. Then it shows those stats and requires clicking through a warning.
  - **Only during setup**, anything goes: create/rename/move channels and categories; delete channels with NO message history (e.g. default voice channels); delete categories with no channels.
  - Fake "last year" layout on the test server for development; optionally also a Discord server template link of last year's real server (readable via GET /guilds/templates/{code} without joining).
  - User will create a second test server ("target") and invite the test bot.
  - Production Postgres is 17.10. `/post_discord/` caller: ignore ("scream test"; nothing important uses it).
- (Resolved 2026-11-10: deployed to staging and production.) Formerly a blocker: this branch wasn't deployed to production; the production bot (in last year's server) must run the tool. Deploy checklist in modernization.md.
- Discord API facts: bots can't create servers (Create Guild no longer documented); Community requires rules + public updates channels; onboarding needs ≥7 default channels (≥5 writable by @everyone) when enabled.

## Bot interface (user, 2026-10-09)

- Menus are still emoji-reaction menus in DMs (`do_menu`, e.g. `hb!join`, `hb!who`, `cleanup_channels`); `/join` uses Discord's native autocomplete. User would like everything moved to native interactions (slash commands with autocomplete, select menus, buttons). discord.py `ui.View` / `ui.Select` are already used for `/join`'s round and puzzle choice.
- Pending user retest (after reloading Discord): `/join` missing from the DM command list (probably client caching of a newly created global command); red "missing permissions" text for some slash commands in DMs. Commands are now registered with `integration_types [0]` (guild install only) and `contexts [0, 1]`, which may explain the latter. Errors are now answered in place and logged with details, so the log viewer should show what happens.

## Review of `cleanup_channels` (discordbot.py, 2026-10-07)

How it works: owner-only `hb!cleanup_channels`; DM menu of modes (Full Rebuild / Create and Fix Only / Fix Only / Dry Run). Snapshots the current hunt's rounds and puzzles once, then:

1. Deletes channels in every non-protected category that aren't named after a current-hunt puzzle slug, are named like `r<digits>-`, and have no `last_message_id`.
2. For each round, creates missing categories (20 puzzles per category).
3. Moves the round's metas to "no category", moves or creates each puzzle's channels by its position in the sorted list, fixes topics, then moves the metas back.

Why nothing regrettable has been lost: only channels with **no messages** are ever deleted, so chat history can't be. Membership (per-member permission overwrites) can be.

Problems found:
- **Confirmed by running it with mocked Discord objects:** "Dry Run" and "Fix Only" crash with `AttributeError: 'NoneType' object has no attribute 'id'` whenever a round has no category or needs another one (a placeholder `None` category reaches `",".join(str(category.id) ...)`). So dry run fails in exactly the interesting case. In Fix Only, rounds processed before the crash have already been changed.
- **Race with puzzle creation:** the puzzle snapshot is taken once, and the deletion pass is slow (it sends one DM per channel considered, and DMs are rate-limited). A puzzle created during a hunt in that window gets its brand-new, empty channel deleted.
- **Scope:** deletion covers every unprotected category in the guild, judged only against the *configured* `HUNT_ID`. With a wrong `HUNT_ID`, or a server shared by two hunts, every empty `r<n>-` channel of the other hunt is deleted. In create mode, categories and channels for the configured hunt are created in whatever guild `DISCORD_GUILD` points at.
- **Name-based identity everywhere:** `_make_category_inner` reuses any category with the same name (could belong to another round or hunt); `get_channel_pair` takes the first channel with that name anywhere in the guild; duplicates are never noticed.
- **"Empty" means only `last_message_id is None`:** voice channels are effectively always "empty"; a text channel people joined but haven't typed in loses its membership when deleted.
- **Churn:** in fix modes, metas are moved out to "no category" and back on *every* run, even when already correct. If the run aborts in between, they're left uncategorized. They can also end up at the bottom of the category instead of the top. Category assignment comes from a puzzle's index in the sorted round, so adding or renumbering one puzzle can shift every later puzzle across a 20-puzzle category boundary, causing mass moves.
- **No error handling:** any Discord API error (permissions, a full category at 50 channels, network) aborts mid-run with partial changes; there's no record of what was done.
- **Noise:** one DM per non-puzzle channel in unprotected categories ("Skipping ..."), every run.
- Meta slugs (`r2m-...`) don't match `r\d+-`, so meta channels are never deletion candidates (inconsistent, but the safe direction).

Implications for the replacement (plan/apply design above): identify channels by stored ID; scope every operation to a hunt and its guild; compute category placement stably (don't renumber everything); no meta shuffle; plan-time preconditions (e.g. `last_message_id`, member overwrites, "created before the plan") checked at apply time; never delete, archive; per-op error handling, continuing or stopping by dependency; audit log.

## Earlier proposal (before the hunt/server requirements; to be revised)

1. Store Discord channel/category IDs and sheet IDs as linked resources; bot looks up by ID, not name.
2. Idempotent "reconcile" task: DB is truth; make Discord/Drive names and categories match. Allow re-linking a channel/sheet to a different puzzle.
3. Puzzle ↔ Round many-to-many (meta-ness on the membership), nested rounds, a primary round for the Discord category.
4. Draft → approved workflow; token-authenticated API for automated drafts.
5. In-app editing UI.

- (User, 2026-11-16) Add `Puzzle.solved_at` (when the answer was set; cleared with it). The solve popup currently orders solves by when each tab noticed them (10 s polls, ~1 min in throttled background tabs); `solved_at` would order them properly and allow "solved N min ago" and solve stats.

- (User, 2026-12-02, #34) Let someone (anyone, admins, or puzzle czars: undecided) mark a round "not important", so it starts collapsed for everyone. Per-browser expand/collapse already exists.

Notes for revision: a Hunt model (owning its Discord guild ID, Drive folder, template sheet, active flag) would replace `HUNT_ID`/`DISCORD_GUILD` env config and fits multi-server. Discord channel/category IDs are globally unique snowflakes, so per-server scoping doesn't affect ID-based lookup, but bot commands need to resolve "which hunt" from the guild a command came from (DMs → primary hunt).
