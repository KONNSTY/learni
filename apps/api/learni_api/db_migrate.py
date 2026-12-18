"""Versionierte, transaktionale Migrationen für die Learni-Serverdatenbank."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

MIGRATIONS = Path(__file__).with_name("postgres")


def migrate(dsn: str, runtime_dsn: str = "") -> list[str]:
    applied = []
    with psycopg.connect(dsn) as conn:
        conn.execute("select pg_advisory_xact_lock(hashtextextended('learni.schema.migrations', 0))")
        conn.execute(
            """create table if not exists public.schema_migrations (
                   name text primary key, checksum text not null, applied_at timestamptz not null default now()
               )""",
        )
        history = dict(conn.execute("select name, checksum from public.schema_migrations"))
        for path in sorted(MIGRATIONS.glob("*.sql")):
            content = path.read_bytes()
            checksum = hashlib.sha256(content).hexdigest()
            if path.name in history:
                if history[path.name] != checksum:
                    raise RuntimeError(f"Migration changed after application: {path.name}")
                continue
            conn.execute(content.decode())
            conn.execute("insert into public.schema_migrations (name, checksum) values (%s, %s)", (path.name, checksum))
            applied.append(path.name)
        if runtime_dsn:
            _grant_runtime(conn, runtime_dsn)
    return applied


def _grant_runtime(conn: psycopg.Connection, runtime_dsn: str) -> None:
    runtime = conninfo_to_dict(runtime_dsn)
    name, password = runtime["user"], runtime["password"]
    owner, database = conn.execute("select current_user, current_database()").fetchone()
    if name == owner or runtime.get("dbname") != database:
        raise RuntimeError("Use a separate runtime role in the Learni database")
    role = sql.Identifier(name)
    pw = sql.Literal(password)
    exists = conn.execute("select 1 from pg_roles where rolname = %s", (name,)).fetchone()
    operation = sql.SQL("alter role" if exists else "create role")
    conn.execute(sql.SQL("{} {} login nosuperuser nocreatedb nocreaterole noinherit noreplication nobypassrls password {}").format(operation, role, pw))
    conn.execute(sql.SQL("grant connect on database {} to {}").format(sql.Identifier(database), role))
    conn.execute("revoke create on schema public from public")
    conn.execute(sql.SQL("grant usage on schema public to {}").format(role))
    conn.execute(sql.SQL("grant select, insert, update, delete on all tables in schema public to {}").format(role))
    conn.execute(sql.SQL("revoke all on public.schema_migrations from {}").format(role))
    conn.execute(sql.SQL("grant usage, select on all sequences in schema public to {}").format(role))
    conn.execute(sql.SQL(
        "grant execute on function public.learni_daily_cost(date), public.learni_stripe_accounts(text), "
        "public.learni_prune_mfa(), public.learni_prune_budget_holds(), public.learni_pending_entitlements() to {}",
    ).format(role))


if __name__ == "__main__":
    versioned = migrate(os.environ["DATABASE_MIGRATION_URL"], os.environ["DATABASE_URL"])
    print(f"Learni: {len(versioned)} Migration(en) angewendet.")
