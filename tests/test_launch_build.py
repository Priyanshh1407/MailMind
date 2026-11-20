"""The launcher never serves a frontend build older than its source."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from scripts.launch import ensure_frontend_build, frontend_build_stale


class FrontendBuildTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mailmind-build-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'frontend' / 'src' / 'components').mkdir(parents=True)
        (self.root / 'frontend' / 'dist').mkdir()
        self.source = self.root / 'frontend' / 'src' / 'components' / 'MoneyPanel.jsx'
        self.source.write_text('old', encoding='utf-8')
        self.built = self.root / 'frontend' / 'dist' / 'index.html'
        self.built.write_text('<html>', encoding='utf-8')
        past = time.time() - 100
        os.utime(self.source, (past, past))

    def touch_source(self):
        future = time.time() + 100
        os.utime(self.source, (future, future))

    def test_a_current_build_is_served_as_it_is(self):
        run = Mock()
        self.assertFalse(frontend_build_stale(self.root))
        self.assertFalse(ensure_frontend_build(self.root, run=run, which=lambda name: 'npm', say=Mock()))
        run.assert_not_called()

    def test_a_changed_source_is_built_before_serving(self):
        self.touch_source()
        self.assertTrue(frontend_build_stale(self.root))
        run = Mock(return_value=Mock(returncode=0, stdout='built', stderr=''))
        self.assertTrue(ensure_frontend_build(self.root, run=run, which=lambda name: 'npm', say=Mock()))
        self.assertEqual(run.call_args.args[0], ['npm', 'run', 'build'])
        self.assertEqual(Path(run.call_args.kwargs['cwd']), self.root / 'frontend')

    def test_a_missing_build_counts_as_stale(self):
        self.built.unlink()
        self.assertTrue(frontend_build_stale(self.root))

    def test_a_failed_build_or_no_npm_stops_instead_of_serving_old_code(self):
        self.touch_source()
        failed = Mock(return_value=Mock(returncode=1, stdout='', stderr='syntax error'))
        with self.assertRaisesRegex(RuntimeError, 'did not start with old code'):
            ensure_frontend_build(self.root, run=failed, which=lambda name: 'npm', say=Mock())
        with self.assertRaisesRegex(RuntimeError, 'npm was not found'):
            ensure_frontend_build(self.root, run=Mock(), which=lambda name: None, say=Mock())


if __name__ == '__main__':
    unittest.main()
