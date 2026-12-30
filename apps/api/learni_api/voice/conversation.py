"""Bounded process-local conversation history and in-flight invalidation."""
from __future__ import annotations

import time
from collections import OrderedDict, deque
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock


@dataclass
class Conversation:
    messages: deque[dict[str, str]]
    has_audio: bool
    updated_at: float


class ConversationBuffer:
    """Process-local conversation context with idle expiry and a bounded size."""

    def __init__(self, max_messages: int = 8, max_conversations: int = 1000, max_idle_seconds: int = 900):
        self.max_messages = max_messages
        self.max_conversations = max_conversations
        self.max_idle_seconds = max_idle_seconds
        self._conversations: OrderedDict[tuple[str, str], Conversation] = OrderedDict()
        self._lock = Lock()
        self._active_turns: dict[str, set[object]] = {}

    @contextmanager
    def turn(self, user_id: str):
        """A clear invalidates already-running turns without retaining user tombstones."""
        lease = object()
        with self._lock:
            self._active_turns.setdefault(user_id, set()).add(lease)
        try:
            yield lease
        finally:
            with self._lock:
                active = self._active_turns.get(user_id)
                if active is not None:
                    active.discard(lease)
                    if not active:
                        self._active_turns.pop(user_id, None)

    def active(self, user_id: str, lease: object) -> bool:
        with self._lock:
            return lease in self._active_turns.get(user_id, ())

    def get(self, user_id: str, context: str, *, allow_audio: bool = True, lease: object | None = None) -> list[dict[str, str]]:
        with self._lock:
            if lease is not None and lease not in self._active_turns.get(user_id, ()):
                return []
            key = (user_id, context)
            self._expire(time.monotonic())
            conversation = self._conversations.get(key)
            if conversation is None:
                return []
            if conversation.has_audio and not allow_audio:
                del self._conversations[key]
                return []
            return list(conversation.messages)

    def remember(self, user_id: str, context: str, messages: list[dict[str, str]], *, has_audio: bool, reset: bool = False, lease: object | None = None) -> None:
        with self._lock:
            if lease is not None and lease not in self._active_turns.get(user_id, ()):
                return
            now = time.monotonic()
            self._expire(now)
            key = (user_id, context)
            conversation = self._conversations.pop(key, None)
            if conversation is None or reset:
                conversation = Conversation(deque(maxlen=self.max_messages), False, now)
            conversation.messages.extend(messages)
            conversation.has_audio |= has_audio
            conversation.updated_at = now
            self._conversations[key] = conversation
            if len(self._conversations) > self.max_conversations:
                self._conversations.popitem(last=False)

    def clear(self, user_id: str) -> None:
        with self._lock:
            self._active_turns.pop(user_id, None)
            for key in [key for key in self._conversations if key[0] == user_id]:
                del self._conversations[key]

    def _expire(self, now: float) -> None:
        cutoff = now - self.max_idle_seconds
        while self._conversations and next(iter(self._conversations.values())).updated_at <= cutoff:
            self._conversations.popitem(last=False)
