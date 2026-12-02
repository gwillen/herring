"""
The Discord and Google integrations can't be exercised without credentials, so these tests only
check that their code still loads and wires up against the installed library versions.
"""
import asyncio
import logging
from unittest import mock

import aiohttp
import discord
from discord.ext import commands
from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings

from herring.celery import app as celery_app
from puzzles import discordbot, redis_state
from .helpers import make_puzzle, make_round, make_user, set_site_settings
from puzzles.models import Puzzle


class CeleryTests(TestCase):
    def test_tasks_registered(self):
        expected = {'puzzles.tasks.post_answer', 'puzzles.tasks.post_update',
                    'puzzles.tasks.create_puzzle_sheet_and_channel', 'puzzles.tasks.create_round_category',
                    'puzzles.tasks.check_connection_to_messaging', 'puzzles.tasks.process_google_sheets_changes',
                    'puzzles.tasks.add_user_to_puzzle',
                    'puzzles.tasks.update_puzzle_link',
                    'puzzles.tasks.post_discord_message'}
        celery_app.loader.import_default_modules()
        self.assertLessEqual(expected, set(celery_app.tasks))

    def test_messaging_task_is_idle_without_celery_listener(self):
        from puzzles.tasks import check_connection_to_messaging
        with mock.patch('puzzles.tasks.redis_client') as redis_client:
            check_connection_to_messaging.apply()
        redis_client.assert_not_called()

    def test_post_update_runs_eagerly(self):
        from puzzles.tasks import post_update
        post_update.delay('no-such-slug', 'tags', 'x')  # returns early when the puzzle is missing


class DiscordBotTests(TestCase):
    def test_listener_bot_registers_cogs_and_commands(self):
        bot = asyncio.run(self.set_up_listener_bot())
        self.assertEqual(set(bot.cogs), {'HerringCog', 'SolvertoolsCog', 'CommandErrorHandler'})
        self.assertLessEqual({'join', 'leave', 'answer', 'anagram'}, {c.name for c in bot.commands})
        guild = discord.Object(id=1)
        self.assertEqual(bot.tree.get_commands(guild=guild), [], "all slash commands should be global")
        self.assertLessEqual({'join', 'synctree', 'answer', 'anagram', 'about'}, {c.name for c in bot.tree.get_commands()})

    def test_commands_offered_in_servers_and_bot_dms_only(self):
        bot = asyncio.run(self.set_up_listener_bot())
        payload = bot.tree.get_command('who').to_dict(bot.tree)
        self.assertEqual(payload['integration_types'], [0])  # guild install only, not user install
        self.assertEqual(sorted(payload['contexts']), [0, 1])  # servers, and DMs with the bot

    def test_channel_commands_are_server_only(self):
        bot = asyncio.run(self.set_up_listener_bot())
        server_only = {c.name for c in bot.tree.get_commands() if c.guild_only}
        self.assertEqual(server_only, {'answer', 'tag', 'untag', 'note', 'leave', 'part', 'synctree'})

    async def set_up_listener_bot(self):
        async with aiohttp.ClientSession() as client:
            bot = discordbot.HerringListenerBot(client)
            with mock.patch.object(discordbot, 'sync_app_commands', mock.AsyncMock()):
                await bot.setup_hook()
            return bot

    def test_announcer_bot_constructs(self):
        self.assertFalse(discordbot.HerringAnnouncerBot().intents.message_content)



class LazyAnnouncerTests(SimpleTestCase):
    def counting_factory(self, result):
        calls = []
        return calls, lambda: calls.append(1) or result

    def test_creates_once_and_forwards_attributes(self):
        calls, factory = self.counting_factory(mock.Mock(name='bot'))
        announcer = discordbot.LazyAnnouncer(factory)
        announcer.post_message('chan', 'hi')
        announcer.post_message('chan', 'again')
        self.assertEqual(len(calls), 1)
        self.assertEqual(announcer.get().post_message.call_count, 2)

    def test_failed_creation_is_not_retried_until_reset(self):
        calls, factory = self.counting_factory(None)
        announcer = discordbot.LazyAnnouncer(factory)
        self.assertIsNone(announcer.get())
        self.assertIsNone(announcer.get())
        announcer.reset()
        announcer.get()
        self.assertEqual(len(calls), 2)

    def test_use_during_creation_raises(self):
        announcer = discordbot.LazyAnnouncer(lambda: announcer.get())
        with self.assertRaises(RuntimeError):
            announcer.get()

    def test_do_in_discord_resets_dead_bot(self):
        dead_bot = mock.Mock(**{'do_in_loop.side_effect': RuntimeError('dead')})
        with mock.patch.object(discordbot, 'DISCORD_ANNOUNCER', discordbot.LazyAnnouncer(lambda: dead_bot)):
            with self.assertRaises(RuntimeError):
                discordbot.do_in_discord(None)
            self.assertIs(discordbot.DISCORD_ANNOUNCER._bot, discordbot.LazyAnnouncer._NOT_CREATED)


class DiscordStatusTests(TestCase):
    def setUp(self):
        redis_state.redis_client().delete(redis_state.LISTENER_HEARTBEAT_KEY)
        self.addCleanup(redis_state.redis_client().delete, redis_state.LISTENER_HEARTBEAT_KEY)

    def test_connected_only_with_a_recent_connected_heartbeat(self):
        self.assertFalse(redis_state.discord_connected())  # never reported, or expired
        redis_state.record_listener_heartbeat(False, 'host worker 1')
        self.assertFalse(redis_state.discord_connected())
        redis_state.record_listener_heartbeat(True, 'host worker 1')
        self.assertTrue(redis_state.discord_connected())
        heartbeat = redis_state.listener_heartbeat()
        self.assertEqual((heartbeat['process'], heartbeat['seconds_ago']), ('host worker 1', 0))

    def test_heartbeat_expires(self):
        redis_state.record_listener_heartbeat(True, 'host worker 1')
        self.assertLessEqual(redis_state.redis_client().ttl(redis_state.LISTENER_HEARTBEAT_KEY),
                             redis_state.DISCORD_STATUS_TTL_SECONDS)


@override_settings(HERRING_ACTIVATE_DISCORD=True, HERRING_ACTIVATE_GAPPS=False)
class WebProcessDiscordTests(TestCase):
    """The web process must never create a Discord connection of its own."""

    def setUp(self):
        from puzzles.tasks import get_service_status
        get_service_status.cache_clear()
        self.addCleanup(get_service_status.cache_clear)
        self.client.force_login(make_user())

    def test_page_data_reads_status_from_redis_without_announcer(self):
        def no_announcer_here():
            raise AssertionError("web request tried to create the announcer bot")
        with mock.patch.object(discordbot, 'DISCORD_ANNOUNCER', discordbot.LazyAnnouncer(no_announcer_here)), \
                mock.patch('puzzles.tasks.discord_connected', return_value=True):
            data = self.client.get('/puzzles/').json()
        self.assertEqual(data['settings']['service_status']['discord'], True)


def empty_tree():
    return discord.app_commands.CommandTree(discord.Client(intents=discord.Intents.none()))


class SyncAppCommandsTests(TestCase):
    def sync(self, stored_fingerprint, force=False):
        bot = mock.Mock(application_id=42, tree=empty_tree())
        bot.tree.sync = mock.AsyncMock(return_value=[])
        redis = mock.Mock(**{'get.return_value': stored_fingerprint})
        with mock.patch.object(discordbot, 'redis_client', return_value=redis):
            asyncio.run(discordbot.sync_app_commands(bot, force=force))
        return bot.tree.sync, redis

    def test_syncs_and_records_fingerprint_when_changed(self):
        tree_sync, redis = self.sync(stored_fingerprint=None)
        self.assertTrue(tree_sync.called)
        redis.set.assert_called_once()

    def test_skips_when_unchanged(self):
        current = discordbot.app_commands_fingerprint(empty_tree())
        tree_sync, _ = self.sync(stored_fingerprint=current.encode())
        tree_sync.assert_not_called()

    def test_force_syncs_even_when_unchanged(self):
        current = discordbot.app_commands_fingerprint(empty_tree())
        tree_sync, _ = self.sync(stored_fingerprint=current.encode(), force=True)
        self.assertTrue(tree_sync.called)


class AboutTests(TestCase):
    @override_settings(HERRING_HOST='http://192.0.2.1:18000')
    def test_about_text(self):
        set_site_settings(hunt_id=2027, discord_guild_id=555)
        from datetime import datetime, timezone
        bot = mock.Mock(started_at=datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc))
        bot.get_guild.return_value.name = 'Hunt 2027'
        text = discordbot.about_text(bot)
        for expected in ['Herring version:', 'http://192.0.2.1:18000', 'running since 2026-11-10 12:00 UTC',
                         'Hunt ID 2027', 'Hunt 2027', '555']:
            self.assertIn(expected, text)


class CommandErrorTests(SimpleTestCase):
    def test_error_messages_and_log_levels(self):
        cases = [(commands.NoPrivateMessage(), 'only works in', logging.INFO),
                 (commands.MissingPermissions(['administrator']), "can't use", logging.WARNING),
                 (commands.BadArgument('nope'), 'failed: nope', logging.INFO),
                 (RuntimeError('bug'), 'problem in Herring', logging.ERROR)]
        for error, text, level in cases:
            with self.subTest(error=error):
                message, logged_level = discordbot.describe_command_error('answer', error)
                self.assertIn(text, message)
                self.assertEqual(logged_level, level)

    def reply(self, interaction):
        user = mock.Mock(send=mock.AsyncMock())
        asyncio.run(discordbot.reply_privately(interaction, user, 'hello'))
        return user.send

    def test_slash_commands_get_an_ephemeral_answer(self):
        interaction = mock.Mock(**{'response.is_done.return_value': False, 'response.send_message': mock.AsyncMock()})
        self.reply(interaction).assert_not_called()
        interaction.response.send_message.assert_awaited_once_with('hello', ephemeral=True)

    def test_already_answered_slash_commands_get_a_followup(self):
        interaction = mock.Mock(**{'response.is_done.return_value': True, 'followup.send': mock.AsyncMock()})
        self.reply(interaction)
        interaction.followup.send.assert_awaited_once_with('hello', ephemeral=True)

    def test_prefix_commands_get_a_dm(self):
        self.reply(None).assert_awaited_once_with('hello')


class DiscordTextTests(TestCase):
    def test_escapes_markdown_and_mentions(self):
        self.assertEqual(discordbot.discord_text('a_b *c* @everyone'), 'a\\_b \\*c\\* @​everyone')

    def test_announcements_escape_text_and_offer_joining(self):
        from puzzles.tasks import post_answer, post_update
        puzzle = make_puzzle(make_round(name='Round_1'), name='Under_score')
        with mock.patch('puzzles.tasks.post_local_and_global') as post:
            post_answer(puzzle.slug, 'a*b')
            post_update(puzzle.slug, 'notes', '~strike~')
        (_, solved_local, solved_global, *_), (_, update_local, update_global) = \
            [call.args for call in post.call_args_list]
        self.assertEqual(post.call_args_list[1].kwargs, {'global_reaction': discordbot.SIGNUP_EMOJI})
        self.assertIn('Confirmed answer: A\\*B', solved_local)
        self.assertIn('"Under\\_score"', solved_global)
        self.assertIn('round Round\\_1', solved_global)
        self.assertIn('\\~strike\\~', update_global)


class WhoTests(TestCase):
    def test_round_listing_leaves_out_solved_puzzles(self):
        round = make_round()
        puzzles = [make_puzzle(round, name=name, number=n, answer=answer)
                   for n, (name, answer) in enumerate([('A', ''), ('B', 'X'), ('C', 'Y')])]
        lines = discordbot._round_status_lines(puzzles, lambda puzzle: puzzle.name)
        self.assertEqual(lines, ['A', '(2 solved puzzles not shown)'])


class PuzzleLinkTests(TestCase):
    def test_replace_topic_link(self):
        replace = discordbot._replace_topic_link
        self.assertEqual(replace('P - Sheet: s - Puzzle: http://old', 'http://old', 'http://new'),
                         'P - Sheet: s - Puzzle: http://new')
        self.assertEqual(replace('P - Sheet: s - Puzzle:', '', 'http://new'), 'P - Sheet: s - Puzzle: http://new')
        self.assertEqual(replace('P - Sheet: s - Puzzle: http://old', 'http://old', ''), 'P - Sheet: s - Puzzle:')
        self.assertIsNone(replace('Our own topic', 'http://old', 'http://new'))

    def test_changing_the_link_queues_a_topic_update(self):
        puzzle = make_puzzle(make_round())
        with mock.patch('puzzles.signals.update_puzzle_link') as update:
            puzzle.hunt_url = 'http://new'
            puzzle.save()
            puzzle.note = 'unrelated'
            puzzle.save()
        update.delay.assert_called_once_with(puzzle.slug, '', 'http://new')

    def test_admin_saves_a_blank_link_as_empty_not_null(self):
        from django.forms import modelform_factory
        form = modelform_factory(Puzzle, fields=['name', 'parent', 'hunt_url', 'answer', 'note', 'tags'])(
            {'name': 'From the admin', 'parent': make_round().id})
        puzzle = form.save()
        self.assertEqual((puzzle.hunt_url, puzzle.answer, puzzle.note, puzzle.tags), ('', '', '', ''))
        self.assertTrue(discordbot._build_topic(puzzle).endswith('Puzzle: '))
