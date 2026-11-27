"""The cleanup script removes only regenerable files, and old backups or chats
when asked, and never the live database, credentials or the newest copies."""
import os
from pathlib import Path
import tempfile
import time
import unittest

from scripts import cleanup


def touch(path, text='x', age=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    if age:
        stamp = time.time() - age
        os.utime(path, (stamp, stamp))
    return path


class CleanupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='mailmind-cleanup-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / 'project'
        self.home = Path(folder.name) / 'home'
        touch(self.root / 'src' / '__pycache__' / 'a.pyc')
        touch(self.root / 'tests' / '__pycache__' / 'b.pyc')
        touch(self.root / 'venv' / 'Lib' / '__pycache__' / 'keep.pyc')          # inside the venv: left alone
        touch(self.root / 'frontend' / 'node_modules' / 'x' / '__pycache__' / 'keep.pyc')
        touch(self.root / 'frontend' / 'test-results' / 'trace.zip')
        touch(self.root / 'frontend' / 'dist' / 'index.html')                  # served by the app: left alone
        touch(self.root / 'data' / 'email_logs.db')
        for index, age in enumerate((300, 200, 100)):
            touch(self.root / 'data' / f'email_logs.backup-2026112{index}.db', age=age)
        chats = cleanup.chat_folder(self.root, self.home)
        touch(chats / 'old.jsonl', age=300)
        touch(chats / 'old' / 'attachment.txt', age=300)
        touch(chats / 'current.jsonl', age=10)
        touch(chats / 'memory' / 'MEMORY.md')
        self.chats = chats

    def names(self, **options):
        return {(group, path.name) for group, path in cleanup.plan(self.root, home=self.home, **options)}

    def test_by_default_only_caches_and_test_leftovers(self):
        self.assertEqual(self.names(), {('cache', '__pycache__'), ('cache', 'test-results')})
        self.assertEqual(len(cleanup.plan(self.root, home=self.home)), 3)

    def test_old_backups_go_only_when_asked_and_the_newest_stay(self):
        backups = {name for group, name in self.names(backups=True) if group == 'backup'}
        self.assertEqual(backups, {'email_logs.backup-20261120.db'})
        self.assertNotIn(('backup', 'email_logs.db'), self.names(backups=True, keep_backups=1))

    def test_old_chats_go_only_when_asked_never_the_current_one_or_memory(self):
        chats = {name for group, name in self.names(chat_history=True) if group == 'chat'}
        self.assertEqual(chats, {'old.jsonl', 'old'})

    def test_a_dry_run_removes_nothing_and_apply_removes_only_the_plan(self):
        cleanup.ROOT, saved = self.root, cleanup.ROOT
        self.addCleanup(setattr, cleanup, 'ROOT', saved)
        cleanup.main([])
        self.assertTrue((self.root / 'src' / '__pycache__').exists())
        cleanup.main(['--apply'])
        self.assertFalse((self.root / 'src' / '__pycache__').exists())
        self.assertFalse((self.root / 'frontend' / 'test-results').exists())
        for kept in ('venv/Lib/__pycache__/keep.pyc', 'frontend/dist/index.html', 'data/email_logs.db',
                     'data/email_logs.backup-20261120.db'):
            self.assertTrue((self.root / kept).exists(), kept)


if __name__ == '__main__':
    unittest.main()
