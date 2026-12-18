"""Serverseitiger PostgreSQL-Store. Nutzerdaten werden über die Firebase-UID adressiert."""
from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .account_scope import account_scope, require_account_match
from .store import KEYS, USER_TABLES, UsageHold

JSON_COLUMNS = {
    "profiles": {"avatar", "settings", "consents", "interests"},
    "learner_state": {"skills", "mistakes"},
    "tutor_profiles": {"preferences"},
    "issued_exercises": {"expected_answer"},
    "analytics_events": {"props"},
}


class DeletedAccountError(RuntimeError):
    pass


class PostgresStore:
    def __init__(self, dsn: str):
        self.pool = ConnectionPool(dsn, min_size=1, max_size=10, timeout=5, open=False, kwargs={"row_factory": dict_row, "connect_timeout": 5})
        self._billing_connection: ContextVar[Connection | None] = ContextVar("billing_connection", default=None)

    @contextmanager
    def _connection(self, uid: str | None = None) -> Iterator[Connection]:
        if uid is not None:
            require_account_match(uid)
        existing = self._billing_connection.get()
        if existing is not None:
            self._set_account(existing, uid)
            yield existing
        else:
            with self.pool.connection() as conn:
                self._set_account(conn, uid)
                yield conn

    @staticmethod
    def _set_account(conn: Connection, uid: str | None) -> None:
        if uid is not None:
            conn.execute("select set_config('learni.uid', %s, true)", (uid,))

    @contextmanager
    def billing_event(self, provider: str, event_id: str, event_type: str) -> Iterator[bool]:
        # The claim, entitlement and analytics changes share one transaction.
        with self.pool.connection() as conn:
            claim = conn.execute(
                """insert into public.billing_webhook_events as events (provider, event_id, event_type, status)
                   values (%s, %s, %s, 'processing')
                   on conflict (provider, event_id) do update
                   set status = 'processing' where events.status <> 'processed'
                   returning event_id""",
                (provider, event_id, event_type),
            ).fetchone()
            if not claim:
                yield False
                return
            token = self._billing_connection.set(conn)
            try:
                yield True
                conn.execute(
                    """update public.billing_webhook_events set status = 'processed', processed_at = now()
                       where provider = %s and event_id = %s""",
                    (provider, event_id),
                )
            finally:
                self._billing_connection.reset(token)

    def open(self) -> None:
        self.pool.open(wait=True, timeout=10)

    def close(self) -> None:
        self.pool.close()

    def check(self) -> None:
        with self.pool.connection() as conn:
            conn.execute("select interests from public.profiles limit 0")
            conn.execute("select entitlement_revision from public.memberships limit 0")
            conn.execute("select note_id from public.studio_notes limit 0")
            conn.execute("select verified_objective_hits from public.studio_progress limit 0")
            conn.execute("select user_id from public.email_mfa_enrollments limit 0")
            conn.execute("select hold_id from public.provider_budget_holds limit 0")
            conn.execute("select subscription_id from public.billing_subscriptions limit 0")
            conn.execute("select message_id from public.billing_mail_outbox limit 0")
            conn.execute("select nonce from public.admob_reward_receipts limit 0")
            if not conn.execute("select row_security_active('public.profiles') as active").fetchone()["active"]:
                raise RuntimeError("The API database role must be subject to row-level security")

    def lock_billing_account(self, user_id: str) -> None:
        conn = self._billing_connection.get()
        if conn is not None:
            self._lock_account(conn, user_id)
            if self._is_deleted(conn, user_id):
                raise DeletedAccountError

    def update_signup_region(self, user_id: str, regional_tier: str) -> None:
        with self._connection(user_id) as conn:
            conn.execute(
                """update public.memberships set regional_tier = %s
                   where user_id = %s and coalesce(source, 'none') in ('none', 'dev-sandbox', 'mock')
                     and regional_tier_locked is not true""",
                (regional_tier, user_id),
            )

    def get(self, table: str, **key: Any) -> dict[str, Any] | None:
        rows = self.select(table, **key)
        return rows[0] if rows else None

    @staticmethod
    def _where(filters: dict[str, Any]) -> sql.Composable:
        if not filters:
            raise ValueError("A filter is required")
        return sql.SQL(" and ").join(sql.SQL("{} = %s").format(sql.Identifier(column)) for column in filters)

    def select(self, table: str, **filters: Any) -> list[dict[str, Any]]:
        if table in USER_TABLES and not filters.get("user_id"):
            raise ValueError("A user filter is required")
        if table not in KEYS:
            raise ValueError("Unknown table")
        query = sql.SQL("select to_jsonb(t) as data from {} as t where {}").format(sql.Identifier("public", table), self._where(filters))
        with self._connection(filters.get("user_id") if table in USER_TABLES else None) as conn:
            return [row["data"] for row in conn.execute(query, list(filters.values()))]

    def stripe_accounts(self, customer: str) -> list[dict[str, Any]]:
        if account_scope.get() is not None:
            raise RuntimeError("Stripe account lookup belongs to billing")
        with self._connection() as conn:
            return list(conn.execute("select user_id from public.learni_stripe_accounts(%s)", (customer,)))

    def prune_mfa(self) -> None:
        with self._connection() as conn:
            conn.execute("select public.learni_prune_mfa()")

    def save_studio_note(self, row: dict[str, Any], limit: int) -> bool:
        uid, language = row["user_id"], row["language"]
        with self._connection(uid) as conn:
            self._lock_account(conn, uid)
            if self._is_deleted(conn, uid):
                raise DeletedAccountError
            count = conn.execute(
                "select count(*) as count from public.studio_notes where user_id = %s and language = %s",
                (uid, language),
            ).fetchone()["count"]
            if count >= limit:
                return False
            conn.execute(
                "insert into public.studio_notes (user_id, language, note_id, body, created_at) values (%s, %s, %s, %s, %s)",
                (uid, language, row["note_id"], row["body"], row["created_at"]),
            )
            return True

    def find_studio_notes(self, user_id: str, language: str, query: str) -> list[str]:
        # The owner and language predicates bound the search to at most 80 small notes.
        with self._connection(user_id) as conn:
            rows = conn.execute(
                """with terms as (
                       select tsvector_to_array(to_tsvector('simple', %s)) as lexemes
                   )
                   select body from public.studio_notes cross join terms
                   cross join lateral (
                       select count(*) as hits from unnest(tsvector_to_array(to_tsvector('simple', body))) as token
                       where token = any(terms.lexemes)
                   ) as relevance
                   where user_id = %s and language = %s and relevance.hits > 0
                   order by relevance.hits desc, created_at desc, note_id
                   limit 4""", (query, user_id, language),
            )
            return [row["body"] for row in rows]

    def pending_entitlements(self) -> list[str]:
        with self._connection() as conn:
            return [row["user_id"] for row in conn.execute("select user_id from public.learni_pending_entitlements()")]

    def sync_entitlement(self, uid: str, publish: Callable[[dict[str, Any]], None]) -> None:
        with self._connection(uid) as conn:
            self._lock_account(conn, uid)
            if self._is_deleted(conn, uid):
                return
            row = conn.execute(
                """select tier, status, trial, expires_at, source, entitlement_revision
                   from public.memberships where user_id = %s and entitlement_revision is not null
                     and entitlement_synced_at is null""", (uid,),
            ).fetchone()
            if row is None:
                return
            publish(row)
            conn.execute("update public.memberships set entitlement_synced_at = now() where user_id = %s", (uid,))

    def prune_budget_holds(self) -> None:
        with self._connection() as conn:
            conn.execute("select public.learni_prune_budget_holds()")

    @staticmethod
    def _lock_budget(conn: Connection, day: str) -> None:
        conn.execute("select pg_advisory_xact_lock(hashtextextended(%s, 2))", (day,))

    @staticmethod
    def _add_usage(conn: Connection, user_id: str, day: str, seconds: int, cents: float) -> None:
        conn.execute(
            """insert into public.usage_daily as usage (user_id, day, ai_seconds, cost_cents)
               values (%s, %s, %s, %s) on conflict (user_id, day) do update set
                 ai_seconds = usage.ai_seconds + excluded.ai_seconds,
                 cost_cents = usage.cost_cents + excluded.cost_cents""",
            (user_id, day, seconds, cents),
        )
        conn.execute(
            """insert into public.provider_daily_costs as totals (day, cost_cents) values (%s, %s)
               on conflict (day) do update set cost_cents = totals.cost_cents + excluded.cost_cents""",
            (day, cents),
        )

    def add_usage(self, user_id: str, day: str, seconds: int, cents: float) -> None:
        with self._connection(user_id) as conn:
            self._lock_budget(conn, day)
            self._lock_account(conn, user_id)
            if self._is_deleted(conn, user_id):
                raise DeletedAccountError
            self._add_usage(conn, user_id, day, seconds, cents)

    def reserve_usage(self, hold: UsageHold, *, seconds_limit: int, cost_limit: float, global_limit: float) -> bool:
        with self._connection(hold.user_id) as conn:
            self._lock_budget(conn, hold.day)
            self._lock_account(conn, hold.user_id)
            if self._is_deleted(conn, hold.user_id):
                raise DeletedAccountError
            usage = conn.execute(
                "select ai_seconds, cost_cents from public.usage_daily where user_id = %s and day = %s",
                (hold.user_id, hold.day),
            ).fetchone() or {"ai_seconds": 0, "cost_cents": 0}
            pending = conn.execute(
                """select coalesce(sum(seconds), 0) as seconds, coalesce(sum(cost_cents), 0) as cents
                   from public.provider_budget_holds where user_id = %s and day = %s""",
                (hold.user_id, hold.day),
            ).fetchone()
            global_used = conn.execute("select public.learni_daily_cost(%s) as total", (hold.day,)).fetchone()["total"]
            if (usage["ai_seconds"] + pending["seconds"] + hold.seconds > seconds_limit
                    or float(usage["cost_cents"] + pending["cents"]) + hold.cents > cost_limit
                    or (global_limit > 0 and float(global_used) + hold.cents > global_limit)):
                return False
            conn.execute(
                "insert into public.provider_budget_holds (hold_id, user_id, day, seconds, cost_cents) values (%s, %s, %s, %s, %s)",
                (hold.hold_id, hold.user_id, hold.day, hold.seconds, hold.cents),
            )
            return True

    def settle_usage(self, hold: UsageHold, seconds: int, cents: float) -> None:
        with self._connection(hold.user_id) as conn:
            self._lock_budget(conn, hold.day)
            self._lock_account(conn, hold.user_id)
            if conn.execute(
                "delete from public.provider_budget_holds where hold_id = %s and user_id = %s and day = %s returning hold_id",
                (hold.hold_id, hold.user_id, hold.day),
            ).fetchone():
                self._add_usage(conn, hold.user_id, hold.day, seconds, cents)

    def spend_studio_credit(self, user_id: str, day: str, limit: int) -> bool:
        if limit <= 0:
            return False
        with self._connection(user_id) as conn:
            self._lock_account(conn, user_id)
            if self._is_deleted(conn, user_id):
                raise DeletedAccountError
            return conn.execute(
                """insert into public.usage_daily as usage (user_id, day, studio_credits) values (%s, %s, 1)
                   on conflict (user_id, day) do update set studio_credits = usage.studio_credits + 1
                   where usage.studio_credits < %s returning studio_credits""",
                (user_id, day, limit),
            ).fetchone() is not None

    def redeem_rewarded_ad(self, user_id: str, language: str, day: str, limit: int,
                           update_hearts: Callable[[dict[str, Any]], dict[str, Any]], *, receipt: tuple[str, str] | None = None) -> dict[str, Any] | None:
        with self._connection(user_id) as conn:
            self._lock_account(conn, user_id)
            if self._is_deleted(conn, user_id):
                raise DeletedAccountError
            if receipt and not conn.execute(
                """insert into public.admob_reward_receipts (transaction_id, nonce, user_id) values (%s, %s, %s)
                   on conflict do nothing returning transaction_id""",
                (*receipt, user_id),
            ).fetchone():
                return None
            reward = conn.execute(
                """insert into public.usage_daily as usage (user_id, day, rewarded_ads) values (%s, %s, 1)
                   on conflict (user_id, day) do update set rewarded_ads = usage.rewarded_ads + 1
                   where usage.rewarded_ads < %s returning rewarded_ads""",
                (user_id, day, limit),
            ).fetchone()
            if reward is None:
                return None
            learner = conn.execute(
                """select to_jsonb(learner) as data from public.learner_state as learner
                   where user_id = %s and language = %s for update""",
                (user_id, language),
            ).fetchone()
            if learner is None:
                raise RuntimeError("Rewarded ad requires a learner state")
            hearts = update_hearts(learner["data"])
            conn.execute(
                """update public.learner_state set hearts = %s, hearts_refill_at = %s
                   where user_id = %s and language = %s""",
                (hearts["hearts"], hearts["hearts_refill_at"], user_id, language),
            )
            if receipt:
                conn.execute("update public.admob_reward_receipts set granted = true where transaction_id = %s", (receipt[0],))
            return hearts

    def admob_reward_status(self, user_id: str, nonce: str) -> bool | None:
        with self._connection(user_id) as conn:
            receipt = conn.execute("select granted from public.admob_reward_receipts where user_id = %s and nonce = %s", (user_id, nonce)).fetchone()
            return receipt["granted"] if receipt else None

    def record_studio_turn(self, user_id: str, language: str, lesson_id: str, day: str, skill: str | None, objective_met: bool, threshold: int) -> dict[str, Any]:
        with self._connection(user_id) as conn:
            self._lock_account(conn, user_id)
            if self._is_deleted(conn, user_id):
                raise DeletedAccountError
            conn.execute(
                "insert into public.studio_activity (user_id, language, day) values (%s, %s, %s) on conflict do nothing",
                (user_id, language, day),
            )
            return conn.execute(
                """insert into public.studio_progress as progress
                     (user_id, language, lesson_id, spoken_turns, last_active_day,
                      vocabulary_notes, grammar_notes, comprehension_notes, verified_objective_hits)
                   values (%s, %s, %s, 1, %s, %s, %s, %s, %s)
                   on conflict (user_id, language, lesson_id) do update set
                     spoken_turns = progress.spoken_turns + 1,
                     last_active_day = greatest(progress.last_active_day, excluded.last_active_day),
                     completed_day = coalesce(progress.completed_day, case when progress.spoken_turns + 1 >= %s then excluded.last_active_day end),
                     verified_objective_hits = progress.verified_objective_hits + excluded.verified_objective_hits,
                     vocabulary_notes = progress.vocabulary_notes + excluded.vocabulary_notes,
                     grammar_notes = progress.grammar_notes + excluded.grammar_notes,
                     comprehension_notes = progress.comprehension_notes + excluded.comprehension_notes
                   returning to_jsonb(progress) as data""",
                (user_id, language, lesson_id, day, int(skill == "vocabulary"), int(skill == "grammar"), int(skill == "comprehension"), int(objective_met), threshold),
            ).fetchone()["data"]

    def daily_cost_cents(self, day: str) -> float:
        with self.pool.connection() as conn:
            row = conn.execute("select public.learni_daily_cost(%s) as total", (day,)).fetchone()
            return float(row["total"])

    def _write(self, table: str, row: dict[str, Any], upsert: bool, *, keep_existing: bool = False) -> dict[str, Any]:
        keys = KEYS[table]
        columns = sql.SQL(", ").join(map(sql.Identifier, row))
        params = sql.SQL(", ").join(sql.Placeholder() for _ in row)
        query = sql.SQL("insert into {} as t ({}) values ({})").format(sql.Identifier("public", table), columns, params)
        if upsert:
            updates = [c for c in row if c not in keys]
            conflict = sql.SQL(", ").join(map(sql.Identifier, keys))
            if updates and not keep_existing:
                assignments = sql.SQL(", ").join(sql.SQL("{0} = excluded.{0}").format(sql.Identifier(column)) for column in updates)
                query += sql.SQL(" on conflict ({}) do update set {}").format(conflict, assignments)
            else:
                query += sql.SQL(" on conflict ({}) do nothing").format(conflict)
        query += sql.SQL(" returning to_jsonb(t) as data")
        args = [Jsonb(v) if k in JSON_COLUMNS.get(table, ()) else v for k, v in row.items()]
        with self._connection(row["user_id"] if table in USER_TABLES else None) as conn:
            if table in USER_TABLES:
                self._lock_account(conn, row["user_id"])
                if self._is_deleted(conn, row["user_id"]):
                    raise DeletedAccountError
            saved = conn.execute(query, args).fetchone()
            if saved is None:
                where = {key: row[key] for key in keys}
                saved = conn.execute(
                    sql.SQL("select to_jsonb(t) as data from {} as t where {}").format(sql.Identifier("public", table), self._where(where)),
                    list(where.values()),
                ).fetchone()
            return saved["data"]

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        return self._write(table, row, False)

    def create_if_missing(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        return self._write(table, row, True, keep_existing=True)

    def upsert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        return self._write(table, row, True)

    def delete(self, table: str, **filters: Any) -> int:
        if table not in KEYS or (table in USER_TABLES and "user_id" not in filters):
            raise ValueError("Invalid delete")
        with self._connection(filters.get("user_id")) as conn:
            return conn.execute(
                sql.SQL("delete from {} where {}").format(sql.Identifier("public", table), self._where(filters)), list(filters.values()),
            ).rowcount

    @staticmethod
    def _lock_account(conn: Connection, user_id: str) -> None:
        conn.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", (user_id,))

    @staticmethod
    def _is_deleted(conn: Connection, user_id: str) -> bool:
        return conn.execute(
            "select 1 from public.account_deletions where uid_hash = sha256(convert_to(%s, 'UTF8'))", (user_id,),
        ).fetchone() is not None

    def account_deleted(self, user_id: str) -> bool:
        with self._connection(user_id) as conn:
            return self._is_deleted(conn, user_id)

    @contextmanager
    def active_account(self, user_id: str) -> Iterator[None]:
        with self._connection(user_id) as conn:
            self._lock_account(conn, user_id)
            if self._is_deleted(conn, user_id):
                raise DeletedAccountError
            yield

    def purge_account(self, user_id: str, remove_files: Callable[[], None]) -> None:
        with self._connection(user_id) as conn:
            self._lock_account(conn, user_id)
            conn.execute(
                """insert into public.account_deletions (uid_hash, pending_uid) values (sha256(convert_to(%s, 'UTF8')), %s)
                   on conflict (uid_hash) do nothing""", (user_id, user_id),
            )
            for table in ("email_mfa_challenges", "email_mfa_sessions", "email_mfa_enrollments", "memberships", "profiles"):
                conn.execute(sql.SQL("delete from {} where user_id = %s").format(sql.Identifier("public", table)), (user_id,))
            remove_files()

    def complete_account_deletion(self, user_id: str) -> None:
        with self._connection(user_id) as conn:
            conn.execute("update public.account_deletions set pending_uid = null where pending_uid = %s", (user_id,))

    def pending_account_deletions(self) -> list[str]:
        with self.pool.connection() as conn:
            return [row["pending_uid"] for row in conn.execute("select pending_uid from public.account_deletions where pending_uid is not null")]

    def enqueue_billing_mail(self, message_id: str, uid: str, event: str, payload: dict[str, Any]) -> None:
        with self._connection(uid) as conn:
            conn.execute(
                """insert into public.billing_mail_outbox (message_id, user_id, event, payload)
                   values (%s, %s, %s, %s) on conflict do nothing""",
                (message_id, uid, event, Jsonb(payload)),
            )

    def claim_billing_mail(self, token: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            return conn.execute(
                """with next_mail as (
                       select message_id from public.billing_mail_outbox where available_at <= now()
                       order by available_at, message_id limit 1 for update skip locked
                   )
                   update public.billing_mail_outbox as mail
                   set claim_token = %s, attempts = attempts + 1, available_at = now() + interval '2 minutes'
                   from next_mail where mail.message_id = next_mail.message_id
                   returning mail.message_id, mail.user_id, mail.event, mail.payload, mail.attempts""",
                (token,),
            ).fetchone()

    def settle_billing_mail(self, message_id: str, token: str, *, sent: bool, retry_seconds: int) -> None:
        with self._connection() as conn:
            if sent:
                conn.execute("delete from public.billing_mail_outbox where message_id = %s and claim_token = %s", (message_id, token))
            else:
                conn.execute(
                    """update public.billing_mail_outbox set claim_token = null, available_at = now() + make_interval(secs => %s)
                       where message_id = %s and claim_token = %s""",
                    (retry_seconds, message_id, token),
                )

    @staticmethod
    def _check_mfa_destination(conn: Connection, uid: str, email_hash: str) -> None:
        enrolled = conn.execute("select email_hash from public.email_mfa_enrollments where user_id = %s", (uid,)).fetchone()
        if enrolled and enrolled["email_hash"] != email_hash:
            from .service import DomainError
            raise DomainError(403, "mfa_email_changed")

    def issue_mfa(self, challenge: str, uid: str, email_hash: str, auth_time: int, code_hash: str) -> bool:
        with self._connection(uid) as conn:
            self._lock_account(conn, uid)
            if self._is_deleted(conn, uid):
                raise DeletedAccountError
            self._check_mfa_destination(conn, uid, email_hash)
            history = conn.execute(
                """select count(*) as total, coalesce(bool_or(created_at > now() - interval '60 seconds'), false) as cooldown
                   from public.email_mfa_challenges where user_id = %s""", (uid,),
            ).fetchone()
            if history["total"] >= 5 or history["cooldown"]:
                return False
            conn.execute("update public.email_mfa_challenges set used_at = now() where email_hash = %s and used_at is null", (email_hash,))
            conn.execute(
                """insert into public.email_mfa_challenges (challenge_id, user_id, email_hash, auth_time, code_hash)
                   values (%s, %s, %s, %s, %s)""", (challenge, uid, email_hash, auth_time, code_hash),
            )
            return True

    def discard_mfa(self, uid: str, challenge: str) -> None:
        with self._connection(uid) as conn:
            conn.execute("update public.email_mfa_challenges set used_at = now() where challenge_id = %s", (challenge,))

    def verify_mfa(self, challenge: str, uid: str, email_hash: str, auth_time: int, code_hash: str, proof_hash: str) -> bool:
        with self._connection(uid) as conn:
            self._lock_account(conn, uid)
            if self._is_deleted(conn, uid):
                raise DeletedAccountError
            self._check_mfa_destination(conn, uid, email_hash)
            result = conn.execute(
                """update public.email_mfa_challenges set attempts = attempts + 1,
                           used_at = case when code_hash = %s or attempts = 4 then now() else null end
                   where challenge_id = %s and user_id = %s and email_hash = %s and auth_time = %s
                     and used_at is null and expires_at > now() and attempts < 5
                   returning code_hash = %s as valid""", (code_hash, challenge, uid, email_hash, auth_time, code_hash),
            ).fetchone()
            if not result or not result["valid"]:
                return False
            conn.execute(
                "insert into public.email_mfa_enrollments (user_id, email_hash) values (%s, %s) on conflict do nothing",
                (uid, email_hash),
            )
            conn.execute(
                "insert into public.email_mfa_sessions (proof_hash, user_id, email_hash, auth_time) values (%s, %s, %s, %s)",
                (proof_hash, uid, email_hash, auth_time),
            )
            return True

    def mfa_allowed(self, uid: str, email_hash: str, auth_time: int, proof_hash: str) -> bool:
        with self._connection(uid) as conn:
            return conn.execute(
                """select 1 from public.email_mfa_sessions
                   join public.email_mfa_enrollments using (user_id, email_hash)
                   where proof_hash = %s and user_id = %s and email_hash = %s and auth_time = %s and expires_at > now()""",
                (proof_hash, uid, email_hash, auth_time),
            ).fetchone() is not None
