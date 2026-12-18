"""Minimal account entitlement projection in Firestore."""
from __future__ import annotations

import hashlib
import logging
import os
from datetime import UTC, datetime
from typing import Any

from firebase_admin import firestore as admin_firestore
from google.api_core.exceptions import FailedPrecondition, GoogleAPIError
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore

from .account_scope import account_scope, require_account_match
from .service import effective_tier

COLLECTION = "learni_entitlements"
PILOT_COLLECTION = "learni_pilot_subscriptions"
log = logging.getLogger("learni.entitlements")


class FirestoreEntitlements:
    def __init__(self, db: firestore.Client):
        self.db = db

    @classmethod
    def connect(cls, identity, database_id: str) -> FirestoreEntitlements:
        if os.environ.get("FIRESTORE_EMULATOR_HOST"):
            return cls(firestore.Client(project=identity.project_id, database=database_id, credentials=AnonymousCredentials()))
        return cls(admin_firestore.client(app=identity, database_id=database_id))

    def document(self, uid: str, collection: str = COLLECTION):
        require_account_match(uid)
        return self.db.collection(collection).document(hashlib.sha256(uid.encode()).hexdigest())

    def publish(self, uid: str, membership: dict[str, Any]) -> None:
        revision = membership["entitlement_revision"]
        allowed = effective_tier(membership, datetime.now(UTC)) == "pro"
        ref = self.document(uid)
        payload = {
            "pro_access": allowed,
            "paid_subscription": allowed and not membership["trial"] and membership["status"] in {"active", "grace"},
            "expires_at": membership["expires_at"],
            "revision": revision,
        }

        snapshot = ref.get(retry=None, timeout=3)
        if not snapshot.exists:
            ref.create(payload, retry=None, timeout=3)
            return
        current = snapshot.to_dict() or {}
        previous_revision = current.get("revision")
        if type(previous_revision) is int and previous_revision > revision:
            raise FailedPrecondition("Firestore revision is ahead of the billing database")
        if current != payload:
            # The precondition prevents a late retry from overwriting a newer revision.
            option = self.db.write_option(last_update_time=snapshot.update_time)
            ref.update(payload, option=option, retry=None, timeout=3)

    def confirms(self, uid: str, revision: int | None) -> bool:
        if revision is None:
            return False
        require_account_match(uid)
        scope = account_scope.get()
        if scope is not None and revision in scope.entitlements:
            return scope.entitlements[revision]
        try:
            data = self.document(uid).get(retry=None, timeout=3).to_dict() or {}
            expiry = data.get("expires_at")
            allowed = (
                type(data.get("revision")) is int and data["revision"] == revision
                and data.get("pro_access") is True
                and (expiry is None or (isinstance(expiry, datetime) and expiry.tzinfo is not None and expiry > datetime.now(UTC)))
            )
        except GoogleAPIError as exc:
            log.warning("Firestore entitlement read failed: %s", type(exc).__name__)
            allowed = False
        if scope is not None:
            scope.entitlements[revision] = allowed
        return allowed

    def delete(self, uid: str) -> None:
        self.document(uid).delete(retry=None, timeout=3)

    def manual_pro_expiry(self, uid: str) -> datetime | None:
        require_account_match(uid)
        scope = account_scope.get()
        if scope is not None and scope.manual_pro_read:
            return scope.manual_pro_expiry
        data = self.document(uid, PILOT_COLLECTION).get(retry=None, timeout=3).to_dict() or {}
        expiry = data.get("expires_at")
        active = (
            data.get("plan") == "pro"
            and data.get("active") is True
            and isinstance(expiry, datetime)
            and expiry.tzinfo is not None
        )
        result = expiry if active else None
        if scope is not None:
            scope.manual_pro_read = True
            scope.manual_pro_expiry = result
        return result

    def delete_manual_subscription(self, uid: str) -> None:
        self.document(uid, PILOT_COLLECTION).delete(retry=None, timeout=3)
