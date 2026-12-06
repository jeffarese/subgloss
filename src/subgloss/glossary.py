"""The glossary: one entry per English word or expression, shared by the whole library.

    {"bodes": {"l": 1, "g": "augurar"}, "make way": {"l": 2, "g": "abrir paso"}, "ship": {"l": 0}}

"l" is the level (0 = never hint, 1 = rare, 2 = advanced, 3 = full), "g" the gloss in
the viewer's native language. A word is glossed once, the first time any film uses
it, so the cost per film falls as the library grows. Bundled seed glossaries (data/
glossaries/<lang>.json.gz) give new installs a head start.

Several processes may share the file (the service, and a `subgloss try` run beside
it): saves take a file lock and merge with what is on disk, so no one's entries are lost.
"""
from __future__ import annotations

import contextlib
import gzip
import json
import logging
import os
import re
import threading
import time
import unicodedata
from importlib import resources
from pathlib import Path

try:
    import fcntl
except ImportError:      # Windows: no cross-process lock
    fcntl = None

log = logging.getLogger("subgloss")


def seed_path(lang: str):
    base = resources.files("subgloss") / "data" / "glossaries"
    for name in (lang, lang.split("-")[0]):
        ref = base / f"{name}.json.gz"
        if ref.is_file():
            return ref
    return None


def available_seeds() -> list[str]:
    base = resources.files("subgloss") / "data" / "glossaries"
    return sorted(p.name[:-len(".json.gz")] for p in base.iterdir() if p.name.endswith(".json.gz"))


def _seed(lang: str) -> dict:
    ref = seed_path(lang)
    if ref is None:
        return {}
    with ref.open("rb") as fh, gzip.open(fh, "rt", encoding="utf-8") as f:
        return json.load(f)


class Glossary:
    def __init__(self, path: Path, lang: str):
        self.path = Path(path)
        self.lang = lang
        self._lock = threading.Lock()
        self.entries: dict[str, dict] = {}
        if self.path.exists():
            try:
                self.entries = self._read()
                return
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                bad = self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}")
                self.path.replace(bad)
                log.warning(f"glossary file was unreadable ({e}); moved to {bad.name}, starting again")
        self.entries = _seed(lang)
        self.save()

    def _read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def __contains__(self, key: str) -> bool:
        return key in self.entries

    def __len__(self) -> int:
        return len(self.entries)

    def get(self, key: str) -> dict | None:
        return self.entries.get(key)

    def missing(self, keys) -> list[str]:
        return sorted(k for k in set(keys) if k not in self.entries)

    def update(self, new: dict[str, dict]) -> None:
        with self._lock:
            self.entries.update(new)
            self._save()

    def save(self) -> None:
        with self._lock:
            self._save()

    @contextlib.contextmanager
    def _file_lock(self):
        if fcntl is None:
            yield
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_name(self.path.name + ".lock"), "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._file_lock():
            if self.path.exists():
                try:
                    self.entries = {**self._read(), **self.entries}
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass      # ours replaces it
            tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps(dict(sorted(self.entries.items())), ensure_ascii=False, indent=0),
                           encoding="utf-8")
            tmp.replace(self.path)


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if c.isalpha())


def is_cognate(word: str, gloss: str) -> bool:
    """The gloss is basically the English word respelled (decoherence = decoherencia):
    a viewer reads it at once, so no hint."""
    w, first = _norm(word), _norm(re.split(r"[,;(/]", gloss)[0])
    n = 0
    while n < min(len(w), len(first)) and w[n] == first[n]:
        n += 1
    return n >= 5 or (n >= 4 and n >= len(w) - 2)
