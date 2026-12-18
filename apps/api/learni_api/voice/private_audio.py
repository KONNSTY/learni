"""Personalisierte Tutor-Antworten im privaten Dateisystem des API-Servers."""
from __future__ import annotations

import hashlib
import re
import shutil
import tempfile
import time
from pathlib import Path

from ..store import Store

AUDIO_NAME = re.compile(r"[0-9a-f]{32}\.(mp3|wav)")
MAX_FILES = 48
MAX_BYTES = 2 * 1024 * 1024
MAX_AGE = 24 * 60 * 60


class PrivateAudio:
    def __init__(self, root: Path, store: Store):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.store = store

    def _directory(self, uid: str) -> Path:
        return self.root / hashlib.sha256(uid.encode()).hexdigest()

    def find(self, uid: str, key: str) -> str | None:
        with self.store.active_account(uid):
            for ext in ("mp3", "wav"):
                name = f"{key}.{ext}"
                if self._current(self._directory(uid) / name):
                    return name
        return None

    @staticmethod
    def _current(path: Path) -> bool:
        try:
            return path.stat().st_mtime > time.time() - MAX_AGE
        except FileNotFoundError:
            return False

    def save(self, uid: str, name: str, audio: bytes) -> None:
        if not AUDIO_NAME.fullmatch(name) or len(audio) > MAX_BYTES:
            raise OSError("Unsupported private audio")
        with self.store.active_account(uid):
            directory = self._directory(uid)
            directory.mkdir(mode=0o700, exist_ok=True)
            existing = [path for path in directory.iterdir() if AUDIO_NAME.fullmatch(path.name) and path.name != name]
            existing.sort(key=lambda path: path.stat().st_mtime if path.exists() else 0, reverse=True)
            for i, path in enumerate(existing):
                if i >= MAX_FILES - 1 or not self._current(path):
                    path.unlink(missing_ok=True)
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as output:
                tmp = Path(output.name)
                try:
                    output.write(audio)
                    output.close()
                    tmp.replace(directory / name)
                finally:
                    tmp.unlink(missing_ok=True)

    def read(self, uid: str, name: str) -> bytes | None:
        if not AUDIO_NAME.fullmatch(name):
            return None
        with self.store.active_account(uid):
            path = self._directory(uid) / name
            try:
                return path.read_bytes() if self._current(path) else None
            except FileNotFoundError:
                return None

    def prune(self) -> None:
        for directory in self.root.iterdir():
            if re.fullmatch(r"[0-9a-f]{64}", directory.name):
                for path in directory.glob("*"):
                    if AUDIO_NAME.fullmatch(path.name) and not self._current(path):
                        path.unlink(missing_ok=True)

    def clear(self, uid: str) -> None:
        directory = self._directory(uid)
        if directory.exists():
            shutil.rmtree(directory)
