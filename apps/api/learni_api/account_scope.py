"""Request identity shared by the SQL store and entitlement reads."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import HTTPException


@dataclass
class AccountScope:
    uid: str
    entitlements: dict[int, bool] = field(default_factory=dict)
    manual_pro_read: bool = False
    manual_pro_expiry: datetime | None = None


account_scope: ContextVar[AccountScope | None] = ContextVar("account_scope", default=None)


@contextmanager
def bind_account(uid: str) -> Iterator[None]:
    token = account_scope.set(AccountScope(uid))
    try:
        yield
    finally:
        account_scope.reset(token)


def require_account_match(uid: str) -> None:
    scope = account_scope.get()
    if scope is not None and scope.uid != uid:
        raise HTTPException(403, "account_scope_mismatch")
