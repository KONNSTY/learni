"""Translate provider billing events into Learni membership changes."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .auth import valid_uid
from .config import Settings
from .service import Service, effective_tier
from .stripe_billing import subscription_status

REVENUECAT_ACTIVE_EVENTS = frozenset({"INITIAL_PURCHASE", "RENEWAL", "PRODUCT_CHANGE", "UNCANCELLATION", "NON_RENEWING_PURCHASE"})
REVENUECAT_MEMBERSHIP_EVENTS = REVENUECAT_ACTIVE_EVENTS | {"BILLING_ISSUE", "EXPIRATION", "CANCELLATION"}

def _track_purchase(svc: Service, uid: str, typ: str, e: dict[str, Any]) -> None:
    """Kauf-KPIs serverseitig aus dem Webhook (Trial-Start, Trial->Paid, Kauf); unabhaengig von der Analytics-Einwilligung, da vertragsnotwendig."""
    name = None
    if typ == "INITIAL_PURCHASE":
        name = "trial_start" if e.get("period_type") == "TRIAL" else "purchase"
    elif typ == "RENEWAL" and e.get("is_trial_conversion"):
        name = "trial_converted"
    elif typ == "NON_RENEWING_PURCHASE":
        name = "purchase"
    if name:
        svc.store.insert("analytics_events", {"user_id": uid, "name": name, "language": None, "props": {"product": str(e.get("product_id", ""))[:60]}, "tier": "pro", "ts": datetime.now(UTC).isoformat()})


def accepts_stripe_environment(event: dict[str, Any], settings: Settings) -> bool:
    return _event_time(event.get("created")) is not None and event.get("livemode") is (not settings.is_dev)


def accepts_revenuecat_event(event: dict[str, Any], settings: Settings) -> bool:
    app_id, product_id = event.get("app_id"), event.get("product_id")
    entitlements = event.get("entitlement_ids")
    return (
        _event_time(event.get("event_timestamp_ms")) is not None
        and event.get("environment") == ("SANDBOX" if settings.is_dev else "PRODUCTION")
        and isinstance(app_id, str) and app_id in settings.revenuecat_app_ids
        and isinstance(product_id, str) and product_id in settings.revenuecat_product_ids
        and isinstance(entitlements, list)
        and any(isinstance(entitlement, str) and entitlement in settings.revenuecat_entitlement_ids for entitlement in entitlements)
    )


def _event_time(value: object) -> int | None:
    return value if type(value) is int and 0 <= value < 2**63 else None


def _older_than(event_time: int | None, applied_time: int | None) -> bool:
    return event_time is not None and applied_time is not None and event_time < applied_time


def _precedence(row: dict[str, Any]) -> tuple[int, float]:
    if row["tier"] != "pro":
        return 3, 0
    expiry = datetime.fromisoformat(row["expires_at"]).timestamp() if row.get("expires_at") else float("inf")
    return (2 if row["status"] == "grace" else 1), -expiry


def _apply_subscription(svc: Service, uid: str, provider: str, subscription_id: str,
                        event_time: int | None, tier: str, status: str, trial: bool, expires_at: str | None) -> bool:
    store = svc.store
    key = {"user_id": uid, "provider": provider, "subscription_id": subscription_id}
    previous = store.get("billing_subscriptions", **key)
    legacy_id = f"legacy:{uid}"
    legacy = store.get("billing_subscriptions", user_id=uid, provider=provider, subscription_id=legacy_id)
    existing = previous or legacy
    row = {**key, "event_time": event_time, "tier": tier, "status": status, "trial": trial, "expires_at": expires_at}
    if existing and (_older_than(event_time, existing.get("event_time")) or (
        event_time is not None and event_time == existing.get("event_time") and _precedence(row) <= _precedence(existing)
    )):
        return False
    svc.ensure_user(uid)
    store.upsert("billing_subscriptions", row)
    if legacy and subscription_id != legacy_id:
        store.delete("billing_subscriptions", user_id=uid, provider=provider, subscription_id=legacy_id)

    current = datetime.now(UTC)
    active = [
        record for record in store.select("billing_subscriptions", user_id=uid)
        if effective_tier({**record, "source": record["provider"]}, current) == "pro"
    ]
    if active:
        selected = max(active, key=lambda record: (
            datetime.fromisoformat(record["expires_at"]) if record.get("expires_at") else datetime.max.replace(tzinfo=UTC),
            not record["trial"], record["provider"],
        ))
        svc.set_membership(uid, "pro", selected["status"], trial=selected["trial"],
                           expires_at=selected.get("expires_at"), source=selected["provider"])
    else:
        svc.set_membership(uid, "free", "expired", expires_at=expires_at, source=provider)
    return True



def apply_stripe_subscription(svc: Service, event: dict[str, Any], identity, *, require_profile: bool, price_ids: frozenset[str] = frozenset()) -> tuple[str, tuple[str, dict[str, Any]] | None] | None:
    """Apply signed Stripe subscription events idempotently and return a transactional email event."""
    event_type = str(event.get("type", ""))
    obj = (event.get("data") or {}).get("object") or {}
    if event_type not in {"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"}:
        return None
    metadata = obj.get("metadata") or {}
    uid = metadata.get("learni_user_id") or metadata.get("user_id") or ""
    customer = obj.get("customer")
    if isinstance(customer, dict):
        customer = customer.get("id")
    customer = str(customer or "")
    if customer:
        matches = svc.store.stripe_accounts(customer)
        if len(matches) > 1:
            return None
        if matches:
            bound_uid = matches[0]["user_id"]
            if uid and uid != bound_uid:
                return None
            uid = bound_uid
    if not valid_uid(uid) or (require_profile and not svc.store.get("profiles", user_id=uid)):
        return None
    svc.store.lock_billing_account(uid)
    previous = svc.membership(uid)
    event_time = _event_time(event.get("created"))
    if previous.get("stripe_customer_id") and previous["stripe_customer_id"] != customer:
        return None
    subscription_id = obj.get("id")
    if not isinstance(subscription_id, str) or not subscription_id or (require_profile and not customer):
        return None
    tier, status, trial = subscription_status(obj)
    price_id, end = _stripe_product(obj, price_ids)
    if price_ids and price_id is None:
        if not svc.store.get("billing_subscriptions", user_id=uid, provider="stripe", subscription_id=subscription_id):
            return None
        tier, status, trial = "free", "expired", False
    if tier == "pro" and end is None:
        return None
    expires_at = datetime.fromtimestamp(end, UTC).isoformat() if end else None
    if not _apply_subscription(svc, uid, "stripe", subscription_id, event_time, tier, status, trial, expires_at):
        return None
    svc.store.upsert("memberships", {"user_id": uid, "stripe_customer_id": customer or previous.get("stripe_customer_id"),
                                     "stripe_subscription_id": subscription_id, "stripe_price_id": price_id or previous.get("stripe_price_id")})

    is_cancellation = event_type == "customer.subscription.deleted" or bool(obj.get("cancel_at_period_end"))
    was_pro = previous.get("tier") == "pro" and previous.get("status") in {"active", "trialing", "grace"}
    if is_cancellation and (tier == "pro" or effective_tier(svc.membership(uid), datetime.now(UTC)) == "free") and was_pro:
        email_event = "subscription.canceled"
    elif tier == "pro" and not was_pro:
        email_event = "subscription.confirmed"
    else:
        return uid, None
    recipient = metadata.get("email") if identity is None else None
    return uid, (email_event, {"user_id": uid, "email": recipient, "tier": tier, "status": status, "expires_at": expires_at})


def _stripe_product(subscription: dict[str, Any], price_ids: frozenset[str]) -> tuple[str | None, int | None]:
    candidates = []
    for item in (subscription.get("items") or {}).get("data") or []:
        if not isinstance(item, dict) or not isinstance(item.get("price"), dict):
            continue
        price = item["price"].get("id")
        if not isinstance(price, str) or (price_ids and price not in price_ids):
            continue
        end = _event_time(item.get("current_period_end")) or _event_time(subscription.get("current_period_end"))
        candidates.append((price, end))
    if not candidates:
        return None, None
    price, end = max(candidates, key=lambda candidate: candidate[1] or 0)
    cap = _event_time(subscription.get("trial_end")) if subscription.get("status") == "trialing" else None
    deadlines = [value for value in (end, cap, _event_time(subscription.get("cancel_at"))) if value and value <= 253402300799]
    return price, min(deadlines, default=None)


def apply_revenuecat(svc: Service, e: dict[str, Any], *, require_profile: bool) -> dict[str, Any]:
    typ = e.get("type", "")
    uid = e.get("app_user_id")
    if typ == "TEST":
        return {"ok": True, "ignored": "test"}
    if typ not in REVENUECAT_MEMBERSHIP_EVENTS:
        return {"ok": True, "ignored": typ}
    if not valid_uid(uid) or uid.startswith("$RCAnonymousID:") or (require_profile and not svc.store.get("profiles", user_id=uid)):
        return {"ok": True, "ignored": "anonymous user"}
    svc.store.lock_billing_account(uid)
    subscription_id = e.get("original_transaction_id")
    if not isinstance(subscription_id, str) or not subscription_id:
        if require_profile:
            return {"ok": True, "ignored": "missing subscription identity"}
        subscription_id = f"legacy:{uid}"
    event_time = _event_time(e.get("event_timestamp_ms"))
    exp_ms = _event_time(e.get("expiration_at_ms"))
    previous = svc.store.get("billing_subscriptions", user_id=uid, provider="revenuecat", subscription_id=subscription_id) or {}
    if typ == "CANCELLATION":
        return {"ok": True}
    if typ == "BILLING_ISSUE":
        exp_ms = _event_time(e.get("grace_period_expiration_at_ms")) or exp_ms
        if not previous:
            return {"ok": True, "ignored": "unknown subscription"}
    exp = datetime.fromtimestamp(exp_ms / 1000, UTC).isoformat() if exp_ms and exp_ms <= 253402300799000 else None
    if typ != "EXPIRATION" and require_profile and exp is None:
        return {"ok": True, "ignored": "missing expiry"}
    trial = e.get("period_type") == "TRIAL"
    if typ == "BILLING_ISSUE":
        tier, status, trial = "pro", "grace", previous["trial"]
    elif typ == "EXPIRATION":
        tier, status, trial = "free", "expired", False
    else:
        tier, status = "pro", "trialing" if trial else "active"
    if not _apply_subscription(svc, uid, "revenuecat", subscription_id, event_time, tier, status, trial, exp):
        return {"ok": True, "ignored": "older event"}
    _track_purchase(svc, uid, typ, e)
    if e.get("country_code"):
        svc.store.upsert("memberships", {"user_id": uid, "regional_tier": svc.regional_tier(e["country_code"]), "regional_tier_locked": True})
    return {"ok": True}
