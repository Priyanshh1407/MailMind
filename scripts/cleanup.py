"""Free disk space: caches, test leftovers, old database backups, old chat files.

    python -m scripts.cleanup                      # dry run: lists what would go and its size
    python -m scripts.cleanup --apply              # removes caches and test leftovers
    python -m scripts.cleanup --apply --backups    # also old database backups (keeps the newest 2)
    python -m scripts.cleanup --apply --chat-history   # also old Claude Code chat files (keeps the newest 1)
    python -m scripts.cleanup --apply --chat-history --keep-chats 0   # every chat file: only after closing Claude Code

Nothing is removed without --apply. Always kept, whatever the flags:
- data/email_logs.db (your live database), credentials, .env and the venv;
- the newest database backups (--keep-backups, default 2);
- the newest chat files (--keep-chats, default 1, the current conversation) and
  Claude Code's memory folder.

Caches and test leftovers are rebuilt on their own when needed: Python
__pycache__ folders, .pytest_cache, .mypy_cache, .ruff_cache, Vite's cache in
frontend/node_modules/.vite, and Playwright's frontend/test-results and
frontend/playwright-report. The built frontend (frontend/dist) is left alone:
the running app serves it.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {'venv', '.venv', 'env', 'node_modules', '.git'}
CACHE_NAMES = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache'}
FIXED = ('frontend/test-results', 'frontend/playwright-report', 'frontend/node_modules/.vite')
BACKUP = re.compile(r'^email_logs\.backup-.+\.db$')


def size_of(path):
    if path.is_file():
        return path.stat().st_size
    total = 0
    for folder, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(folder) / name).stat().st_size
            except OSError:
                pass
    return total


def human(count):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if count < 1024 or unit == 'GB':
            return f'{count:.0f} {unit}' if unit == 'B' else f'{count:.1f} {unit}'
        count /= 1024


def caches(root):
    """Regenerable caches and test leftovers inside the project."""
    found = []
    for folder, dirs, _files in os.walk(root):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        for name in list(dirs):
            if name in CACHE_NAMES:
                found.append(Path(folder) / name)
                dirs.remove(name)
    found += [root / item for item in FIXED if (root / item).exists()]
    return found


def old_backups(root, keep):
    """Database backups in data/, oldest first, all but the newest `keep`."""
    data = root / 'data'
    if not data.is_dir():
        return []
    backups = sorted((path for path in data.iterdir() if path.is_file() and BACKUP.match(path.name)),
                     key=lambda path: path.stat().st_mtime)
    return backups[:max(0, len(backups) - keep)]


def chat_folder(root, home=None):
    """Claude Code keeps a project's chats in ~/.claude/projects/<the project path, dashed>."""
    name = re.sub(r'[^A-Za-z0-9]', '-', str(root))
    return Path(home or Path.home()) / '.claude' / 'projects' / name


def old_chats(folder, keep):
    """Chat files (and each one's folder of attachments), oldest first, all but the newest `keep`.
    The memory folder is never included."""
    if not folder.is_dir():
        return []
    chats = sorted((path for path in folder.glob('*.jsonl') if path.is_file()), key=lambda path: path.stat().st_mtime)
    found = []
    for chat in chats[:max(0, len(chats) - keep)]:
        found.append(chat)
        companion = chat.with_suffix('')
        if companion.is_dir() and companion.name != 'memory':
            found.append(companion)
    return found


def plan(root, *, backups=False, chat_history=False, keep_backups=2, keep_chats=1, home=None):
    """(group, path) for everything the chosen options would remove."""
    items = [('cache', path) for path in caches(root)]
    if backups:
        items += [('backup', path) for path in old_backups(root, keep_backups)]
    if chat_history:
        items += [('chat', path) for path in old_chats(chat_folder(root, home), keep_chats)]
    protected = {root / 'data' / 'email_logs.db', root / '.env', root / 'credentials.json', root / 'venv'}
    return [(group, path) for group, path in items if path not in protected]


def remove(path):
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        path.unlink()


def main(argv=None):
    sys.stdout.reconfigure(errors='replace')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true', help='remove the listed items (default: only list them)')
    parser.add_argument('--backups', action='store_true', help='also old database backups in data/')
    parser.add_argument('--keep-backups', type=int, default=2, help='newest backups to keep (default 2)')
    parser.add_argument('--chat-history', action='store_true', help='also old Claude Code chat files for this project')
    parser.add_argument('--keep-chats', type=int, default=1,
                        help='newest chat files to keep (default 1; 0 removes the current one too: close Claude Code first)')
    args = parser.parse_args(argv)
    items = plan(ROOT, backups=args.backups, chat_history=args.chat_history,
                 keep_backups=max(1, args.keep_backups), keep_chats=max(0, args.keep_chats))
    total = 0
    for group, path in items:
        size = size_of(path)
        total += size
        shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        print(f'{group:<7} {human(size):>9}  {shown}')
    print(f'\n{len(items)} item(s), {human(total)}.')
    if not args.apply:
        print('Dry run: nothing was removed. Add --apply to remove them.')
        return 0
    if args.chat_history and args.keep_chats == 0:
        print('Removing every chat file for this project: make sure Claude Code is closed.')
    for _group, path in items:
        remove(path)
    print(f'Removed {len(items)} item(s), freed about {human(total)}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
