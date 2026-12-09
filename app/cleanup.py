"""Read-only storage scans and explicit, recoverable cleanup plans."""
from __future__ import annotations
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import hashlib
import os
from pathlib import Path
import re
import shutil
import time

from .personal_files import personal_roots
from .tools import _is_link_or_junction

SKIP = {'.git', '.venv', 'node_modules', '__pycache__', '.ssh', '.aws', '.codex', '$recycle.bin'}
MAX_HASH_FILE = 512 * 1024 * 1024
MAX_HASH_TOTAL = 2 * 1024 * 1024 * 1024


def human_size(size: int) -> str:
    value = float(size)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if value < 1024 or unit == 'TB':
            return f'{value:.1f} {unit}'
        value /= 1024


def safe_path(path: Path, root: Path) -> Path:
    root = Path(os.path.abspath(root))
    path = Path(os.path.abspath(path))
    try:
        parts = path.relative_to(root).parts
    except ValueError as exc:
        raise ValueError('The item is outside the scanned folder.') from exc
    if _is_link_or_junction(root):
        raise ValueError('The scanned folder is a linked location.')
    current = root
    for part in parts:
        current = current / part
        if _is_link_or_junction(current):
            raise ValueError('Linked items are excluded from cleanup.')
    return current


def fingerprint(path: Path) -> tuple:
    stat = path.stat()
    return (stat.st_size, stat.st_mtime_ns, getattr(stat, 'st_birthtime', stat.st_ctime), stat.st_ino)


def digest(path: Path, cancel_event=None) -> str:
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError('Scan stopped.')
            hasher.update(block)
    return hasher.hexdigest()


@dataclass
class ScanFile:
    path: Path
    size: int
    created: float
    stamp: tuple


@dataclass
class CleanupCandidate:
    file: ScanFile
    reason: str
    keeper: Path | None = None
    checksum: str | None = None


@dataclass
class CleanupPlan:
    root: Path
    category: str
    days: int | None
    older: bool
    files: list[ScanFile] = field(default_factory=list)
    candidates: list[CleanupCandidate] = field(default_factory=list)
    limited: bool = False
    free_bytes: int = 0
    scan_error: str = ''

    @property
    def scope(self):
        period = (f'created more than {self.days} days ago' if self.older else f'created in the last {self.days} days') if self.days else 'all dates'
        return f'{self.root} · {self.category} · {period}'

    def summary(self):
        total = sum(file.size for file in self.files)
        preview = sum(item.file.size for item in self.candidates)
        label = {'duplicates': 'verified extra copies', 'notebooks': 'Python notebooks',
                 'installers': 'installers / archives', 'large': 'large files', 'all': 'files'}.get(self.category, self.category)
        lines = [f'Scanned {len(self.files)} files ({human_size(total)}) in {self.root.name}.',
                 f'Found {len(self.candidates)} {label} for review ({human_size(preview)}).']
        if self.free_bytes:
            lines.append(f'{human_size(self.free_bytes)} currently free on this drive.')
        if self.days:
            lines.append(f"Date filter: {'older than' if self.older else 'last'} {self.days} days, using file creation date.")
        if self.category == 'duplicates':
            lines.append('Compared contents; one existing copy is kept in every group. Different versions stay untouched.')
        if self.limited:
            lines.append('The scan reached a time/size limit; these results cover only the files checked.')
        if self.scan_error:
            lines.append(self.scan_error)
        lines.append('Nothing removed. Open Review cleanup to see files and choose what to move to the Recycle Bin.')
        return '\n'.join(lines)


def scan_folder(root: Path, category='duplicates', days=None, older=False, cancel_event=None, checksum_cache=None) -> CleanupPlan:
    root = Path(root)
    plan = CleanupPlan(root, category, days, older)
    safe_path(root, root)
    if not root.is_dir():
        raise ValueError('That folder is not available.')
    try:
        plan.free_bytes = shutil.disk_usage(root).free
    except OSError:
        pass
    queue = deque([root]); deadline = time.monotonic() + 20
    while queue and len(plan.files) < 30000 and time.monotonic() < deadline:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError('Scan stopped.')
        directory = queue.popleft()
        try:
            safe_path(directory, root)
            with os.scandir(directory) as entries:
                for entry in entries:
                    if time.monotonic() >= deadline or len(plan.files) >= 30000:
                        plan.limited = True; break
                    path = Path(entry.path)
                    if entry.name.casefold() in SKIP or _is_link_or_junction(path):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        queue.append(path); continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    try:
                        stat = path.stat(follow_symlinks=False)
                        if stat.st_nlink > 1: continue
                        stamp = (stat.st_size, stat.st_mtime_ns, getattr(stat, 'st_birthtime', stat.st_ctime), stat.st_ino)
                        plan.files.append(ScanFile(path, stat.st_size, stamp[2], stamp))
                    except OSError:
                        plan.limited = True
        except (OSError, ValueError):
            plan.limited = True
    plan.limited |= bool(queue)
    cutoff = (datetime.now() - timedelta(days=days)).timestamp() if days else None
    def eligible(file):
        return cutoff is None or (file.created < cutoff if older else file.created >= cutoff)
    if category == 'duplicates':
        by_size = defaultdict(list)
        for file in plan.files:
            if file.size: by_size[file.size].append(file)
        budget = 0; hash_deadline = time.monotonic() + 40
        for size, group in by_size.items():
            if len(group) < 2 or not any(eligible(file) for file in group): continue
            if size > MAX_HASH_FILE:
                plan.limited = True; continue
            by_hash = defaultdict(list)
            for file in group:
                if budget + size > MAX_HASH_TOTAL or time.monotonic() >= hash_deadline:
                    plan.limited = True; break
                try:
                    before = fingerprint(file.path)
                    cache_key = (str(file.path), file.stamp)
                    checksum = checksum_cache.get(cache_key) if checksum_cache is not None else None
                    if checksum is None:
                        checksum = digest(file.path, cancel_event)
                        budget += size
                        if checksum_cache is not None: checksum_cache[cache_key] = checksum
                    if before != file.stamp or fingerprint(file.path) != before:
                        plan.limited = True; continue
                    by_hash[checksum].append(file)
                except OSError:
                    plan.limited = True
            for checksum, copies in by_hash.items():
                # Keep the oldest existing copy, including a copy outside the date filter.
                copies.sort(key=lambda file: (file.created, len(file.path.name), str(file.path).casefold()))
                keeper = copies[0]
                for file in copies[1:]:
                    if eligible(file):
                        plan.candidates.append(CleanupCandidate(file, 'Identical contents', keeper.path, checksum))
    else:
        extensions = {'.ipynb'} if category == 'notebooks' else {'.exe', '.msi', '.msix', '.zip', '.7z', '.rar'} if category == 'installers' else None
        for file in plan.files:
            if not eligible(file): continue
            if extensions and file.path.suffix.casefold() not in extensions: continue
            if category == 'large' and file.size < 50 * 1024 * 1024: continue
            plan.candidates.append(CleanupCandidate(file, 'Matches your filter; review before removal'))
    plan.candidates.sort(key=lambda item: (-item.file.size, str(item.file.path).casefold()))
    return plan


def recycle_selected(plan: CleanupPlan, indices: list[int], *, confirmed=False, recycle=None, cancel_event=None) -> dict:
    if not confirmed:
        raise ValueError('Review and confirm the selected files first.')
    selected = list(dict.fromkeys(indices))
    if not selected or any(not isinstance(i, int) or i < 0 or i >= len(plan.candidates) for i in selected):
        raise ValueError('Choose valid files from this scan.')
    if recycle is None:
        from send2trash import send2trash
        recycle = send2trash
    moved, skipped = [], []
    for index in selected:
        item = plan.candidates[index]
        try:
            if cancel_event is not None and cancel_event.is_set(): break
            target = safe_path(item.file.path, plan.root)
            if not target.is_file() or target.stat().st_nlink > 1 or fingerprint(target) != item.file.stamp:
                raise ValueError('File changed after scanning; scan again.')
            if item.keeper:
                keeper = safe_path(item.keeper, plan.root)
                if keeper == target or not keeper.is_file():
                    raise ValueError('The copy to keep is missing.')
                if digest(target, cancel_event) != item.checksum or digest(keeper, cancel_event) != item.checksum:
                    raise ValueError('Contents changed; duplicate removal was skipped.')
            recycle(str(target))
            moved.append(str(target))
        except (OSError, ValueError) as exc:
            skipped.append(f'{item.file.path.name}: {exc}')
    return {'moved': moved, 'skipped': skipped}


class CleanupSession:
    def __init__(self):
        self.root = None
        self.category = 'duplicates'
        self.days = None
        self.older = False
        self.plan = None
        self.active = False
        self.checksum_cache = {}
        self.last_request = None

    def handle(self, prompt: str, history: list, cancel_event=None) -> str | None:
        text = ' '.join(prompt.casefold().split())
        previous = ' '.join(str(item.get('content','')).casefold() for item in history[-10:] if item.get('role') == 'user')
        cleanup_words = r'\b(clean\s*up|cleaning|declutter|duplicates?|duplicate copies|same names?|same file|free\s+(?:up\s+)?(?:disk\s+)?space|optim[isz]e\s+(?:my\s+)?(?:disk\s+)?space|storage scan|scan.*(?:downloads|desktop|documents))\b'
        trigger = bool(re.search(cleanup_words, text) or re.search(
            r"(?:delete|remove|recycle).*(?:notebooks?|installers?|all files)|taking up space|storage usage|disk usage|clean.*(?:downloads|desktop|documents)|optim[isz]e.*(?:storage|disk space)", text))
        if re.match(r"^(?:open|launch|read|write|create|rename|move)\b", text) and not trigger:
            return None
        if not trigger and re.match(r"^(?:what|why|how|explain|tell me|who|write|summari[sz]e)\b", text) and not re.search(r"cleanup|scan|duplicates?|files?|notebooks?|downloads|desktop|documents|space", text):
            return None
        related = bool(re.search(r'\b(downloads|desktop|documents|last|past|days?|weeks?|months?|notebooks?|installers?|largest|older|recent|remove|delete|recycle|keep|copies|only|all files|check|scan|yes|do it|your own|list it|those|them|sure|okay|ok)\b', text))
        if text in {'cancel cleanup', 'stop cleanup', 'forget cleanup', 'cancel'} and self.active:
            self.active = False; self.plan = None
            return 'Cleanup cancelled. Nothing removed.'
        if not trigger and not (related and (self.active or re.search(cleanup_words, previous))):
            return None
        roots = personal_roots()
        location = re.search(r'\bdownloads\b', text) or re.search(r'\b(desktop|documents)\b', text)
        if location:
            self.root = next((path for label,path in roots.items() if label.casefold() == location.group(0)), None)
        if not self.active:
            for entry in history[-10:]:
                if entry.get('role') != 'user': continue
                old_text = str(entry.get('content', '')).casefold()
                if re.search(r'\bnotebooks?\b|\.ipynb', old_text): self.category = 'notebooks'
                elif re.search(r'\bduplicates?|same names?|same file|copies\b', old_text): self.category = 'duplicates'
                old_span = re.search(r'(\d+)\s*(days?|weeks?|months?)', old_text)
                if old_span:
                    self.days = max(1,min(3650,int(old_span[1]) * (7 if old_span[2].startswith('week') else 30 if old_span[2].startswith('month') else 1)))
                    self.older = 'older than' in old_text
                elif re.search(r'(?:past|last)\s+(?:a\s+|one\s+)?month',old_text): self.days = 30
        if self.root is None:
            # Recover the last explicit location from user messages when continuing saved chat.
            old = re.findall(r'\b(downloads|desktop|documents)\b', previous)
            name = old[-1] if old else 'downloads'
            self.root = next((path for label,path in roots.items() if label.casefold() == name), None)
        if self.root is None:
            return 'Choose Downloads, Desktop or Documents to scan; that folder is unavailable here.'
        if re.search(r'\bnotebooks?\b|\.ipynb', text): self.category = 'notebooks'
        elif re.search(r'\bduplicates?|same names?|same file|copies\b', text): self.category = 'duplicates'
        elif re.search(r'\binstallers?|archives?\b', text): self.category = 'installers'
        elif re.search(r'\blargest|large files|big files\b', text): self.category = 'large'
        elif re.search(r'(?:delete|remove|recycle)\s+(?:all\s+)?(?:the\s+)?files\b', text): self.category = 'all'
        span = re.search(r'(\d+)\s*(days?|weeks?|months?)', text)
        if span:
            self.days = max(1, min(3650, int(span[1]) * (7 if span[2].startswith('week') else 30 if span[2].startswith('month') else 1)))
            self.older = bool(re.search(r'older than|more than.*ago',text))
        elif re.search(r'(?:past|last)\s+(?:a\s+|one\s+)?month', text): self.days = 30; self.older = False
        elif re.search(r'(?:past|last)\s+(?:a\s+|one\s+)?week', text): self.days = 7; self.older = False
        elif re.search(r'all dates|any age|no date|all time',text): self.days = None
        self.active = True
        if self.plan and re.fullmatch(r'(?:yes|okay|ok|do it|delete them|remove them|go ahead)[.! ]*',text):
            return 'Your scan is ready. Open Review cleanup, select the files, then confirm Move to Recycle Bin.'
        request = (self.root, self.category, self.days, self.older)
        if self.plan and request == self.last_request and not re.search(r'rescan|scan again|refresh|check again', text):
            return self.plan.summary()
        self.plan = None
        if len(self.checksum_cache) > 30000: self.checksum_cache.clear()
        self.plan = scan_folder(self.root, self.category, self.days, self.older, cancel_event, self.checksum_cache)
        self.last_request = request
        return self.plan.summary()
