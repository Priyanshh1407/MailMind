"""The repository privacy guard run by the GitHub workflow (fake inputs only)."""
import unittest

from scripts.check_repository import findings

FAKE_GOOGLE = 'AIza' + 'x' * 35
FAKE_GROQ = 'gsk_' + 'y' * 48


class RepositoryGuardTest(unittest.TestCase):
    def check(self, files):
        return findings(list(files), read=lambda name: files[name].encode('utf-8'))

    def test_private_files_are_refused(self):
        found = self.check({'.env': 'X=1', 'credentials.json': '{}', 'data/email_logs.db': '', 'logs/app.log': '',
                            'models/model.safetensors': '', '.env.example': 'GEMINI_API_KEY=', 'src/app.py': 'ok'})
        self.assertEqual(sorted(name for name, _why in found),
                         ['.env', 'credentials.json', 'data/email_logs.db', 'logs/app.log', 'models/model.safetensors'])

    def test_keys_are_found_in_any_file_and_never_printed(self):
        found = self.check({'docs/notes.md': f'key {FAKE_GOOGLE}', 'fixtures/x.jsonl': FAKE_GROQ, 'README.md': 'clean'})
        self.assertEqual([name for name, _why in found], ['docs/notes.md', 'fixtures/x.jsonl'])
        self.assertTrue(all(FAKE_GOOGLE not in why and FAKE_GROQ not in why for _name, why in found))


if __name__ == '__main__':
    unittest.main()
