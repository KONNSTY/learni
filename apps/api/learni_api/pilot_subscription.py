"""Operate manual pilot subscriptions with Firebase Admin credentials."""
from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime, timedelta

import firebase_admin
from firebase_admin import auth

from .account_mail import send_smtp
from .auth import firebase_app, valid_uid
from .config import Settings
from .entitlements import PILOT_COLLECTION, FirestoreEntitlements


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("grant", "revoke"))
    parser.add_argument("uid")
    parser.add_argument("--confirm-project", required=True)
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()
    settings = Settings.from_env()
    if not settings.manual_pro_pilot or args.confirm_project != settings.firebase_project_id:
        parser.error("select the configured pilot Firebase project explicitly")
    if not valid_uid(args.uid) or not 1 <= args.days <= 90:
        parser.error("provide a valid Firebase UID and a period of 1 to 90 days")
    if not settings.smtp_configured:
        parser.error("configure authenticated Learni SMTP")
    identity = firebase_app(settings)
    try:
        user = auth.get_user(args.uid, app=identity)
        if args.action == "grant" and (not user.email or not user.email_verified or user.disabled):
            parser.error("the account must have a verified email and be enabled for a grant")
        entitlements = FirestoreEntitlements.connect(identity, settings.firestore_database_id or "(default)")
        document = entitlements.document(args.uid, PILOT_COLLECTION)
        active = args.action == "grant"
        now = datetime.now(UTC)
        expiry = now + timedelta(days=args.days) if active else now
        document.set({"plan": "pro", "active": active, "expires_at": expiry}, retry=None, timeout=5)
        event = "subscription.activated" if active else "subscription.canceled"
        if not user.email or not user.email_verified or not send_smtp(settings, event, {"email": user.email}):
            print("Subscription saved. Notification delivery failed.", file=sys.stderr)
            return 2
        print(f"Subscription saved. Notification accepted by SMTP. Active until {expiry.isoformat()}.")
        return 0
    finally:
        firebase_admin.delete_app(identity)


if __name__ == "__main__":
    raise SystemExit(main())
