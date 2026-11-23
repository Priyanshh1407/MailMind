"""Fail if the repository holds anything private.

Run by the GitHub workflow on every push, and locally with
    python -m scripts.check_repository

It checks only files tracked by git, and fails on:
- private files: .env, credentials.json, OAuth tokens, databases, logs,
  the data/ folder, model weights;
- anything that looks like a provider key or bot token, in any tracked file.
It prints the file and the kind of finding, never the secret itself.
"""
import re
import subprocess
import sys

PRIVATE_NAMES = re.compile(
    r'(?i)(?:^|/)(?:\.env(?:\.[^/]*)?|credentials\.json|token\.json|client_secret[^/]*\.json)$'
    r'|(?:^|/)data/|\.(?:db|sqlite3?|db-wal|db-shm|log|safetensors|pt|bin|onnx)$')
ALLOWED = {'.env.example'}
SECRETS = (
    ('Google API key', re.compile(r'AIza[0-9A-Za-z_-]{35}')),
    ('Groq API key', re.compile(r'gsk_[0-9A-Za-z]{40,}')),
    ('OpenAI-style key', re.compile(r'sk-[0-9A-Za-z]{40,}')),
    ('Telegram bot token', re.compile(r'\b\d{8,10}:AA[0-9A-Za-z_-]{30,}\b')),
    ('Google OAuth client secret', re.compile(r'GOCSPX-[0-9A-Za-z_-]{20,}')),
    ('private key', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')),
)


def tracked_files():
    output = subprocess.run(['git', 'ls-files', '-z'], capture_output=True, check=True).stdout
    return [name for name in output.decode('utf-8').split('\0') if name]


def findings(files, read=lambda name: open(name, 'rb').read()):
    found = []
    for name in files:
        if name.rsplit('/', 1)[-1] not in ALLOWED and PRIVATE_NAMES.search(name):
            found.append((name, 'a private file is tracked'))
            continue
        try:
            text = read(name).decode('utf-8', errors='ignore')
        except OSError:
            continue
        for label, pattern in SECRETS:
            if pattern.search(text):
                found.append((name, f'looks like a {label}'))
    return found


def main():
    found = findings(tracked_files())
    for name, why in found:
        print(f'{name}: {why}')
    print('Repository check:', 'FAILED' if found else 'no private files or secrets found')
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
