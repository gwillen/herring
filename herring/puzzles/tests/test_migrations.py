from io import StringIO

from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase


class MigrationTests(TestCase):
    def test_no_missing_migrations(self):
        """Models (including fields from third-party libraries) must match the migrations."""
        out = StringIO()
        try:
            call_command('makemigrations', '--check', '--dry-run', stdout=out)
        except SystemExit:
            self.fail(f"Models have changes not reflected in migrations:\n{out.getvalue()}")


class TextFieldsNotNullMigrationTests(TransactionTestCase):
    """0019 turns blank-as-NULL text (as the admin used to save it) into ''."""
    before = [('puzzles', '0018_team_settings')]
    after = [('puzzles', '0019_text_fields_not_null')]

    def test_nulls_become_blank(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.before)
        old = executor.loader.project_state(self.before).apps
        round = old.get_model('puzzles', 'Round').objects.create(name='R', hunt_url=None)
        old.get_model('puzzles', 'Puzzle').objects.create(
            parent_id=round.id, name='P', slug='p', hunt_id=0, answer=None, note=None, tags=None, hunt_url=None)
        executor = MigrationExecutor(connection)
        executor.migrate(self.after)
        new = executor.loader.project_state(self.after).apps
        puzzle = new.get_model('puzzles', 'Puzzle').objects.values('answer', 'note', 'tags', 'hunt_url').get()
        self.assertEqual(puzzle, {'answer': '', 'note': '', 'tags': '', 'hunt_url': ''})
        self.assertEqual(new.get_model('puzzles', 'Round').objects.get().hunt_url, '')

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
