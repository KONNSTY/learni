"""Einmaliger, expliziter Import eines eingefrorenen Supabase-Bestands."""
from __future__ import annotations

import argparse
import os
import re
from collections import defaultdict
from collections.abc import Iterator
from typing import Any

import firebase_admin
import psycopg
from firebase_admin import auth
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .auth import firebase_app
from .config import Settings
from .store import KEYS
from .store_postgres import JSON_COLUMNS

TABLES = ("languages", *(table for table in KEYS if table != "studio_notes"), "league_entries", "friendships")
PROVIDERS = {"google": "google.com", "apple": "apple.com"}
BCRYPT = re.compile(r"\$2[aby]\$[0-9]{2}\$[./A-Za-z0-9]{53}")


def legacy_accounts(source: psycopg.Connection) -> list[auth.ImportUserRecord]:
    identities = defaultdict(list)
    query = """select user_id, provider, coalesce(identity_data->>'sub', to_jsonb(i)->>'provider_id') as sub
               from auth.identities as i"""
    for identity in source.execute(query):
        identities[str(identity["user_id"])].append(identity)

    rows = source.execute(
        """select id, email, encrypted_password, email_confirmed_at, banned_until,
                  (banned_until > now()) as banned, to_jsonb(u) as extra
           from auth.users as u order by id""",
    )
    records = []
    emails = set()
    subjects = set()
    for row in rows:
        uid = str(row["id"])
        email = row["email"]
        extra = row["extra"]
        if extra.get("deleted_at"):
            continue
        if not email or extra.get("is_anonymous") or extra.get("phone"):
            raise RuntimeError("Bestand enthält anonyme Konten, Konten ohne E-Mail oder mit Telefon. Vor dem Import zuordnen.")
        if email.lower() in emails:
            raise RuntimeError("Bestand enthält doppelte E-Mail-Adressen.")
        emails.add(email.lower())
        password = row["encrypted_password"] or ""
        if password and not BCRYPT.fullmatch(password):
            raise RuntimeError("Bestand enthält ein Passwort-Hashformat außerhalb von bcrypt.")
        linked = []
        for identity in identities[uid]:
            provider = identity["provider"]
            if provider == "email":
                continue
            subject = identity["sub"]
            if provider not in PROVIDERS or not subject or (provider, subject) in subjects:
                raise RuntimeError("Bestand enthält unbekannte, unvollständige oder doppelte externe Identitäten.")
            if not row["email_confirmed_at"]:
                raise RuntimeError("Bestand enthält externe Identitäten mit unbestätigter E-Mail-Adresse.")
            subjects.add((provider, subject))
            linked.append(auth.UserProvider(uid=subject, provider_id=PROVIDERS[provider]))
        records.append(auth.ImportUserRecord(
            uid=uid, email=email, email_verified=bool(row["email_confirmed_at"]),
            disabled=bool(row["banned"]), provider_data=linked,
            password_hash=password.encode() if password else None,
        ))
    return records


def _providers(user: Any) -> set[tuple[str, str]]:
    return {(p.provider_id, p.uid) for p in user.provider_data if p.provider_id != "password"}


def preflight_firebase(identity, records: list[auth.ImportUserRecord], resume: bool) -> list[auth.ImportUserRecord]:
    targets = {u.uid: u for u in auth.list_users(app=identity).iterate_all()}
    pending = []
    for record in records:
        existing = targets.pop(record.uid, None)
        if existing is None:
            pending.append(record)
        elif not (resume and existing.email == record.email and existing.email_verified == record.email_verified
                  and existing.disabled == record.disabled and _providers(existing) == _providers(record)):
            raise RuntimeError("Firebase enthält eine UID-Kollision. Fortsetzen ist nur mit unveränderten Konten aus diesem Import möglich.")
    if targets:
        raise RuntimeError("Das Firebase-Ziel enthält weitere Konten. Das Ziel für die Übernahme isolieren.")
    return pending


def _source_rows(source: psycopg.Connection, table: str) -> Iterator[dict]:
    schema_table = f"public.{table}"
    if not source.execute("select to_regclass(%s) as name", (schema_table,)).fetchone()["name"]:
        if table in {"billing_webhook_events", "explanations", "league_entries", "friendships"}:
            return
        raise RuntimeError(f"Quelltabelle fehlt: {table}")
    with source.cursor(name=f"migration_{table}") as rows:
        rows.execute(sql.SQL("select * from {}").format(sql.Identifier("public", table)))
        yield from rows


def _copy_data(source: psycopg.Connection, target: psycopg.Connection, records: list[auth.ImportUserRecord]) -> dict[str, int]:
    users = {u.uid for u in records}
    counts = {}
    for table in TABLES:
        table_id = sql.Identifier("public", table)
        if table != "languages" and target.execute(sql.SQL("select 1 from {} limit 1").format(table_id)).fetchone():
            raise RuntimeError(f"Die Zieltabelle {table} muss für den Import leer sein.")
        columns = {
            row["column_name"] for row in target.execute(
                "select column_name from information_schema.columns where table_schema = 'public' and table_name = %s", (table,),
            )
        }
        copied = 0
        profiles = set()
        for row in _source_rows(source, table):
            where_user = [column for column in ("user_id", "friend_id") if column in row]
            for column in where_user:
                row[column] = str(row[column])
                if row[column] not in users:
                    raise RuntimeError(f"Quelltabelle {table} enthält verwaiste oder gelöschte Nutzerreferenzen.")
            values = {k: v for k, v in row.items() if k in columns}
            names = sql.SQL(", ").join(map(sql.Identifier, values))
            params = sql.SQL(", ").join(sql.Placeholder() for _ in values)
            override = sql.SQL(" overriding system value") if table == "analytics_events" else sql.SQL("")
            query = sql.SQL("insert into {} ({}){} values ({})").format(table_id, names, override, params)
            if table == "languages":
                query += sql.SQL(" on conflict (code) do nothing")
            target.execute(query, [Jsonb(v) if v is not None and k in JSON_COLUMNS.get(table, ()) else v for k, v in values.items()])
            copied += 1
            if table == "profiles":
                profiles.add(row["user_id"])
        if table == "profiles":
            for uid in users - profiles:
                target.execute("insert into public.profiles (user_id) values (%s)", (uid,))
        counts[table] = copied
    sequence = target.execute("select coalesce(max(id), 0) + 1 as next_id from public.analytics_events").fetchone()
    target.execute(sql.SQL("alter table public.analytics_events alter column id restart with {}").format(sql.Literal(sequence["next_id"])))
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Übernimmt Konten und Lernstand. Standard ist eine Prüfung mit Rollback.")
    parser.add_argument("--resume", action="store_true", help="Erlaubt unveränderte Firebase-Konten aus einem unterbrochenen Import.")
    parser.add_argument("--confirm-project", required=True, help="Explizite Ziel-Projekt-ID")
    args = parser.parse_args()
    settings = Settings.from_env()
    if args.confirm_project != settings.firebase_project_id or not settings.database_url:
        parser.error("FIREBASE_PROJECT_ID und DATABASE_URL müssen auf das geprüfte Ziel zeigen")
    source_dsn = os.environ.get("LEGACY_SUPABASE_DATABASE_URL")
    if not source_dsn or source_dsn == settings.database_url:
        parser.error("LEGACY_SUPABASE_DATABASE_URL muss auf die separate Quelle zeigen")
    identity = firebase_app(settings)
    try:
        with psycopg.connect(source_dsn, row_factory=dict_row) as source, psycopg.connect(settings.database_url, row_factory=dict_row) as target:
            source.execute("set transaction isolation level repeatable read read only")
            # Serialize migration commands and prevent application writes during the data transfer.
            target.execute("select pg_advisory_xact_lock(hashtextextended('learni.legacy.import', 0))")
            target.execute(
                sql.SQL("lock table {} in share row exclusive mode").format(sql.SQL(", ").join(sql.Identifier("public", table) for table in TABLES)),
            )
            records = legacy_accounts(source)
            pending = preflight_firebase(identity, records, args.resume)
            counts = _copy_data(source, target, records)
            if args.apply:
                for offset in range(0, len(pending), 1_000):
                    batch = pending[offset:offset + 1_000]
                    options = {"hash_alg": auth.UserImportHash.bcrypt()} if any(user.password_hash for user in batch) else {}
                    result = auth.import_users(batch, app=identity, **options)
                    if result.failure_count:
                        raise RuntimeError(f"Firebase hat {result.failure_count} Konten im aktuellen Paket abgelehnt. Datenbankimport zurückgerollt.")
                target.commit()
            else:
                target.rollback()
            print(f"{'Import abgeschlossen' if args.apply else 'Prüfung abgeschlossen'} · {len(records)} Konten · {sum(counts.values())} Quelldatensätze.")
    except RuntimeError as error:
        parser.exit(status=1, message=f"{error}\n")
    except Exception as error:
        parser.exit(status=1, message=f"Import fehlgeschlagen ({type(error).__name__}). Prüfe den Zustand beider Ziele vor einem erneuten Lauf.\n")
    finally:
        firebase_admin.delete_app(identity)


if __name__ == "__main__":
    main()
