"""Persistenzvertrag und isolierter Dev-/Test-Store."""
from __future__ import annotations

import copy
import itertools
import re
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from threading import RLock
from typing import Any, Protocol

KEYS: dict[str, tuple[str, ...]] = {
    "profiles": ("user_id",),
    "studio_progress": ("user_id", "language", "lesson_id"),
    "studio_notes": ("user_id", "language", "note_id"),
    "studio_activity": ("user_id", "language", "day"),
    "memberships": ("user_id",),
    "learner_state": ("user_id", "language"),
    "item_states": ("user_id", "language", "item_id"),
    "tutor_profiles": ("user_id", "language"),
    "usage_daily": ("user_id", "day"),
    "issued_exercises": ("user_id", "exercise_id"),
    "analytics_events": ("id",),
    "billing_webhook_events": ("provider", "event_id"),
    "billing_subscriptions": ("user_id", "provider", "subscription_id"),
    "explanations": ("language", "ui_language", "item_id"),
}
SHARED_TABLES = frozenset({"explanations"})  # Inhalte ohne Personenbezug (kein user_id)
USER_TABLES = tuple(t for t in KEYS if t not in SHARED_TABLES and t not in {"analytics_events", "billing_webhook_events"}) + ("analytics_events",)


@dataclass(frozen=True)
class UsageHold:
    hold_id: str
    user_id: str
    day: str
    seconds: int
    cents: float


class Store(Protocol):
    def stripe_accounts(self, customer: str) -> list[dict[str, Any]]: ...
    def save_studio_note(self, row: dict[str, Any], limit: int) -> bool: ...
    def find_studio_notes(self, user_id: str, language: str, query: str) -> list[str]: ...
    def get(self, table: str, **key: Any) -> dict[str, Any] | None: ...
    def upsert(self, table: str, row: dict[str, Any]) -> dict[str, Any]: ...
    def select(self, table: str, **filters: Any) -> list[dict[str, Any]]: ...
    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]: ...
    def delete(self, table: str, **filters: Any) -> int: ...
    def create_if_missing(self, table: str, row: dict[str, Any]) -> dict[str, Any]: ...
    def daily_cost_cents(self, day: str) -> float: ...
    def spend_studio_credit(self, user_id: str, day: str, limit: int) -> bool: ...
    def add_usage(self, user_id: str, day: str, seconds: int, cents: float) -> None: ...
    def reserve_usage(self, hold: UsageHold, *, seconds_limit: int, cost_limit: float, global_limit: float) -> bool: ...
    def settle_usage(self, hold: UsageHold, seconds: int, cents: float) -> None: ...
    def redeem_rewarded_ad(self, user_id: str, language: str, day: str, limit: int,
                           update_hearts: Callable[[dict[str, Any]], dict[str, Any]], *, receipt: tuple[str, str] | None = None) -> dict[str, Any] | None: ...
    def record_studio_turn(self, user_id: str, language: str, lesson_id: str, day: str, skill: str | None, objective_met: bool, threshold: int) -> dict[str, Any]: ...
    def account_deleted(self, user_id: str) -> bool: ...
    def active_account(self, user_id: str) -> AbstractContextManager: ...
    def purge_account(self, user_id: str, remove_files: Callable[[], None]) -> None: ...
    def complete_account_deletion(self, user_id: str) -> None: ...
    def billing_event(self, provider: str, event_id: str, event_type: str) -> AbstractContextManager[bool]: ...
    def lock_billing_account(self, user_id: str) -> None: ...
    def update_signup_region(self, user_id: str, regional_tier: str) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {t: [] for t in KEYS}
        self.auth_users_deleted: list[str] = []
        self._lock = RLock()
        self._ids = itertools.count(1)
        self._usage_holds: dict[str, UsageHold] = {}

    def daily_cost_cents(self, day: str) -> float:
        with self._lock:
            return (sum(float(row.get("cost_cents", 0.0)) for row in self.select("usage_daily", day=day))
                    + sum(hold.cents for hold in self._usage_holds.values() if hold.day == day))

    def reserve_usage(self, hold: UsageHold, *, seconds_limit: int, cost_limit: float, global_limit: float) -> bool:
        with self._lock:
            if self.account_deleted(hold.user_id):
                return False
            pending = [item for item in self._usage_holds.values() if item.user_id == hold.user_id and item.day == hold.day]
            usage = self.get("usage_daily", user_id=hold.user_id, day=hold.day) or {}
            if (usage.get("ai_seconds", 0) + sum(item.seconds for item in pending) + hold.seconds > seconds_limit
                    or usage.get("cost_cents", 0) + sum(item.cents for item in pending) + hold.cents > cost_limit
                    or (global_limit > 0 and self.daily_cost_cents(hold.day) + hold.cents > global_limit)):
                return False
            self._usage_holds[hold.hold_id] = hold
            return True

    def settle_usage(self, hold: UsageHold, seconds: int, cents: float) -> None:
        with self._lock:
            if self._usage_holds.pop(hold.hold_id, None) is not None and not self.account_deleted(hold.user_id):
                self.add_usage(hold.user_id, hold.day, seconds, cents)

    def add_usage(self, user_id: str, day: str, seconds: int, cents: float) -> None:
        with self._lock:
            row = self.get("usage_daily", user_id=user_id, day=day) or {"user_id": user_id, "day": day}
            row["ai_seconds"] = row.get("ai_seconds", 0) + seconds
            row["cost_cents"] = row.get("cost_cents", 0.0) + cents
            self.upsert("usage_daily", row)

    def spend_studio_credit(self, user_id: str, day: str, limit: int) -> bool:
        with self._lock:
            row = self.get("usage_daily", user_id=user_id, day=day) or {"user_id": user_id, "day": day}
            used = row.get("studio_credits", 0)
            if used >= limit:
                return False
            row["studio_credits"] = used + 1
            self.upsert("usage_daily", row)
            return True

    def redeem_rewarded_ad(self, user_id: str, language: str, day: str, limit: int,
                           update_hearts: Callable[[dict[str, Any]], dict[str, Any]], *, receipt: tuple[str, str] | None = None) -> dict[str, Any] | None:
        with self._lock:
            usage_key = {"user_id": user_id, "day": day}
            usage = self.get("usage_daily", **usage_key) or {}
            used = usage.get("rewarded_ads", 0)
            if used >= limit:
                return None
            learner_key = {"user_id": user_id, "language": language}
            learner = self.get("learner_state", **learner_key)
            if learner is None:
                raise RuntimeError("Rewarded ad requires a learner state")
            hearts = update_hearts(learner)
            self.upsert("usage_daily", {**usage_key, "rewarded_ads": used + 1})
            self.upsert("learner_state", {**learner_key, **hearts})
            return hearts

    def record_studio_turn(self, user_id: str, language: str, lesson_id: str, day: str, skill: str | None, objective_met: bool, threshold: int) -> dict[str, Any]:
        with self._lock:
            key = {"user_id": user_id, "language": language, "lesson_id": lesson_id}
            row = self.get("studio_progress", **key) or key
            row["spoken_turns"] = row.get("spoken_turns", 0) + 1
            row["last_active_day"] = day
            row["verified_objective_hits"] = row.get("verified_objective_hits", 0) + int(objective_met)
            if row["spoken_turns"] >= threshold and not row.get("completed_day"):
                row["completed_day"] = day
            if skill in {"vocabulary", "grammar", "comprehension"}:
                column = skill + "_notes"
                row[column] = row.get(column, 0) + 1
            self.create_if_missing("studio_activity", {"user_id": user_id, "language": language, "day": day})
            return self.upsert("studio_progress", row)

    def account_deleted(self, user_id: str) -> bool:
        return user_id in self.auth_users_deleted

    @contextmanager
    def active_account(self, user_id: str) -> Iterator[None]:
        with self._lock:
            yield

    def create_if_missing(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            return self.get(table, **{k: row[k] for k in KEYS[table]}) or self.insert(table, row)

    def stripe_accounts(self, customer: str) -> list[dict[str, Any]]:
        return self.select("memberships", stripe_customer_id=customer)

    def save_studio_note(self, row: dict[str, Any], limit: int) -> bool:
        with self._lock:
            notes = self.select("studio_notes", user_id=row["user_id"], language=row["language"])
            if len(notes) >= limit:
                return False
            self.insert("studio_notes", row)
            return True

    def find_studio_notes(self, user_id: str, language: str, query: str) -> list[str]:
        terms = set(re.findall(r"\w+", query.casefold()))
        rows = self.select("studio_notes", user_id=user_id, language=language)
        scored = [(len(terms.intersection(re.findall(r"\w+", row["body"].casefold()))), row) for row in rows]
        return [row["body"] for score, row in sorted(scored, key=lambda entry: (entry[0], entry[1]["created_at"]), reverse=True)[:4] if score]

    def _match(self, row: dict[str, Any], filters: dict[str, Any]) -> bool:
        return all(row.get(k) == v for k, v in filters.items())

    def get(self, table: str, **key: Any) -> dict[str, Any] | None:
        for row in self.tables[table]:
            if self._match(row, key):
                return copy.deepcopy(row)
        return None

    def upsert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        key = {k: row[k] for k in KEYS[table]}
        for i, existing in enumerate(self.tables[table]):
            if self._match(existing, key):
                merged = {**existing, **copy.deepcopy(row)}
                self.tables[table][i] = merged
                return copy.deepcopy(merged)
        self.tables[table].append(copy.deepcopy(row))
        return copy.deepcopy(row)

    def select(self, table: str, **filters: Any) -> list[dict[str, Any]]:
        return [copy.deepcopy(r) for r in self.tables[table] if self._match(r, filters)]

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        row = copy.deepcopy(row)
        if "id" in KEYS[table] and "id" not in row:
            row["id"] = next(self._ids)
        self.tables[table].append(row)
        return copy.deepcopy(row)

    def delete(self, table: str, **filters: Any) -> int:
        keep = [r for r in self.tables[table] if not self._match(r, filters)]
        n = len(self.tables[table]) - len(keep)
        self.tables[table] = keep
        return n

    def purge_account(self, user_id: str, remove_files: Callable[[], None]) -> None:
        with self._lock:
            remove_files()
            for table in USER_TABLES:
                self.delete(table, user_id=user_id)
            if user_id not in self.auth_users_deleted:
                self.auth_users_deleted.append(user_id)

    def complete_account_deletion(self, user_id: str) -> None:
        pass

    def lock_billing_account(self, user_id: str) -> None:
        # billing_event already holds the store lock.
        pass

    def update_signup_region(self, user_id: str, regional_tier: str) -> None:
        with self._lock:
            membership = self.get("memberships", user_id=user_id)
            if membership and membership.get("source") in (None, "none", "dev-sandbox", "mock") and not membership.get("regional_tier_locked"):
                self.upsert("memberships", {"user_id": user_id, "regional_tier": regional_tier})

    @contextmanager
    def billing_event(self, provider: str, event_id: str, event_type: str) -> Iterator[bool]:
        with self._lock:
            key = {"provider": provider, "event_id": event_id}
            previous = self.get("billing_webhook_events", **key)
            if previous and previous["status"] == "processed":
                yield False
                return
            yield True
            self.upsert("billing_webhook_events", {**key, "event_type": event_type, "status": "processed"})
