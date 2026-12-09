"""Find and open personal documents without extending workspace write privileges."""
from collections import deque
import os
from pathlib import Path
import re
import time

from .tools import _is_link_or_junction

DOCUMENT_TYPES = {'.pdf', '.doc', '.docx', '.odt', '.rtf', '.txt', '.md', '.csv', '.xlsx', '.xls',
                  '.ppt', '.pptx', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.mp3', '.wav', '.mp4'}
SKIP = {'.git', '.venv', 'node_modules', '__pycache__', 'appdata', '$recycle.bin', '.aws', '.ssh', '.codex'}


def personal_roots() -> dict[str, Path]:
    home = Path.home()
    roots = {name: home / name for name in ('Desktop', 'Documents', 'Downloads')}
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
                for name, value in (('Desktop', 'Desktop'), ('Documents', 'Personal'),
                                    ('Downloads', '{374DE290-123F-4565-9164-39C4925E467B}')):
                    try:
                        roots[name] = Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    # Keep both redirected and local folders visible when both exist.
    for name in ('Desktop', 'Documents', 'Downloads'):
        local = home / name
        if local != roots[name] and local.is_dir():
            roots['Local ' + name] = local
    return {name: path for name, path in roots.items() if path.is_dir()}


def _normal(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', text.casefold())


def _validate(path: Path, roots: dict[str, Path]) -> Path:
    if '..' in path.parts or '\x00' in str(path):
        raise ValueError('That path is not a valid personal document path.')
    absolute = Path(os.path.abspath(path))
    for root in roots.values():
        root = Path(os.path.abspath(root))
        try:
            relative = absolute.relative_to(root)
        except ValueError:
            continue
        current = root
        # The OS-known root can itself be redirected; descendants cannot redirect elsewhere.
        for part in relative.parts:
            if ':' in part:
                raise ValueError('Alternate data streams cannot be opened.')
            current = current / part
            if _is_link_or_junction(current):
                raise ValueError('Linked items cannot be opened through personal-folder search.')
        if not current.exists() or not (current.is_file() or current.is_dir()):
            raise ValueError('That item no longer exists.')
        if current.is_file() and current.suffix.casefold() not in DOCUMENT_TYPES:
            raise ValueError('This opener supports folders and common documents/media, not programs or scripts.')
        return current
    raise ValueError('Choose an item in Desktop, Documents or Downloads.')


def find_personal_items(query: str, *, roots=None, cancel_event=None) -> dict:
    roots = personal_roots() if roots is None else roots
    query = query.strip().strip('\"\'')
    selected = roots
    # Understand "notes on my desktop", "Desktop/notes" and "desktop folder notes".
    location = re.search(r'\s+(?:on|in|from)\s+(?:my\s+|the\s+)?(desktop|documents|downloads)$', query, re.I)
    prefix = re.match(r'^(?:my\s+)?(desktop|documents|downloads)(?=$|[/\\\s])(?:[/\\]|\s+(?:folder\s+)?)?(.*)$', query, re.I)
    scope = location.group(1) if location else prefix.group(1) if prefix else None
    if scope:
        selected = {label: root for label, root in roots.items() if label.casefold().endswith(scope.casefold())}
        query = query[:location.start()] if location else prefix.group(2)
        query = query.strip().strip('\"\'')
        if not query:
            return {'matches': [{'path': str(path), 'type': 'folder', 'score': 100} for path in selected.values()], 'truncated': False}
    if Path(query).is_absolute():
        try:
            target = _validate(Path(query), roots)
            return {'matches': [{'path': str(target), 'type': 'folder' if target.is_dir() else 'file', 'score': 100}], 'truncated': False}
        except ValueError as exc:
            return {'matches': [], 'message': str(exc), 'truncated': False}
    wanted = _normal(query)
    if not wanted or '..' in Path(query).parts:
        return {'matches': [], 'message': 'Please give a file or folder name.', 'truncated': False}
    queue = deque((path, 0) for path in selected.values())
    matches, visited = [], set()
    scanned = 0
    deadline = time.monotonic() + 4
    while queue and scanned < 16000 and time.monotonic() < deadline:
        if cancel_event is not None and cancel_event.is_set():
            return {'matches': [], 'message': 'Search cancelled.', 'truncated': True}
        directory, depth = queue.popleft()
        key = os.path.normcase(str(directory))
        if key in visited:
            continue
        visited.add(key)
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    scanned += 1
                    if scanned >= 16000 or time.monotonic() >= deadline:
                        break
                    path = Path(entry.path)
                    if entry.name.casefold() in SKIP or _is_link_or_junction(path):
                        continue
                    is_folder = entry.is_dir(follow_symlinks=False)
                    if is_folder and depth < 7:
                        queue.append((path, depth + 1))
                    if not is_folder and path.suffix.casefold() not in DOCUMENT_TYPES:
                        continue
                    name, stem = _normal(path.name), _normal(path.stem)
                    score = 100 if wanted == name else 95 if wanted == stem else 60 if len(wanted) >= 3 and wanted in name else 0
                    if score:
                        matches.append({'path': str(path), 'type': 'folder' if is_folder else 'file', 'score': score})
        except OSError:
            continue
    matches.sort(key=lambda row: (-row['score'], row['path'].casefold()))
    best = matches[0]['score'] if matches else 0
    return {'matches': [row for row in matches if row['score'] == best],
            'truncated': bool(queue) or scanned >= 16000 or time.monotonic() >= deadline}


def open_personal_item(path: str, *, roots=None) -> str:
    try:
        target = _validate(Path(path), personal_roots() if roots is None else roots)
        os.startfile(str(target))
        return f'Opened {target.name}.\nLocation: {target}'
    except (OSError, ValueError, AttributeError) as exc:
        return f'Could not open that item: {exc}'
