"""FastAPI-Anwendung (Orchestrator-Backend)."""
from __future__ import annotations

import asyncio
import base64
import logging
import math
import os
import tempfile
import time
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import firebase_admin
from anyio import CancelScope
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from google.api_core.exceptions import GoogleAPIError
from psycopg import OperationalError
from psycopg_pool import PoolTimeout
from starlette.concurrency import run_in_threadpool

from . import schemas as M
from .account_mail import notify as notify_account
from .admob import AdMobRewards
from .auth import MFA_HEADER, AuthUser, current_user, delete_firebase_user, deleting_user, firebase_app, firebase_user, revoke_apple_token
from .billing_mail import deliver_billing_mail
from .config import RemoteConfig, Settings
from .content import ContentLibrary
from .email_mfa import EmailMFA
from .engine.studio import LESSON_XP, MIN_SPOKEN_TURNS, StudioCurriculum, learner_context, lesson_public, matches_objective, studio_feedback
from .entitlements import FirestoreEntitlements
from .events import ev
from .guardrails import GuardrailError, sanitize_user_text, validate_llm_turn, wrap_user_text
from .local_auth import LocalAuthStore
from .prompts import PromptLibrary, curriculum_summary
from .providers.base import ProviderError
from .providers.factory import Providers, build_providers
from .routes.account_mail import register_account_mail_routes
from .routes.billing import register_billing_routes
from .security import RateLimiter, RedisRateLimiter, SecurityHeadersMiddleware, enforce
from .service import DomainError, Service
from .store import MemoryStore, Store
from .store_postgres import DeletedAccountError, PostgresStore
from .voice.input_audio import prepare_audio
from .voice.pipeline import LatencyTracker, TurnInput, VoicePipeline
from .voice.private_audio import PrivateAudio
from .voice.tts_cache import TTSCache

log = logging.getLogger("learni.api")
VERSION = "1.0.0"


def create_app(settings: Settings | None = None, store: Store | None = None, providers: Providers | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.validate_account_config(database_injected=store is not None)
    cfg = RemoteConfig(settings)
    lib = ContentLibrary(settings.content_dir, settings.allow_draft_content)
    if store is None:
        store = PostgresStore(settings.database_url) if settings.database_url else MemoryStore()
    postgres = store if isinstance(store, PostgresStore) else None
    rewards = (AdMobRewards(settings.admob_reward_secret, settings.admob_reward_unit_ids)
               if postgres and len(settings.admob_reward_secret) >= 32 and settings.admob_reward_unit_ids else None)
    identity = firebase_app(settings) if settings.firebase_project_id else None
    entitlements = (FirestoreEntitlements.connect(identity, settings.firestore_database_id or "(default)")
                    if identity and postgres and (not settings.is_dev or settings.firestore_database_id or os.environ.get("FIRESTORE_EMULATOR_HOST"))
                    else None)
    if settings.manual_pro_pilot and entitlements is None:
        raise RuntimeError("The manual Pro pilot requires Firestore")
    providers = providers or build_providers(settings, cfg)
    if settings.manual_pro_pilot and not settings.is_dev and providers.mock_names:
        raise RuntimeError("The live pilot requires real providers: " + ", ".join(providers.mock_names))
    prompts = PromptLibrary(settings.content_dir)
    studio = StudioCurriculum(settings.content_dir, {lang["code"] for lang in lib.languages})
    studio_paid_credits = max(0, int(os.environ.get("STUDIO_PAID_DAILY_CREDITS", "0")))
    if settings.manual_pro_pilot:
        studio_paid_credits = settings.pilot_daily_budget_cents // settings.pilot_credit_reserve_cents
    cache_root = Path(os.environ.get("AUDIO_CACHE_DIR") or (Path(tempfile.gettempdir()) / "learni-audio-cache"))
    private_audio = PrivateAudio(settings.private_audio_dir or cache_root.with_name(f"{cache_root.name}-private"), store)
    if cache_root.resolve().is_relative_to(private_audio.root) or private_audio.root.is_relative_to(cache_root.resolve()):
        raise RuntimeError("Public cache and private audio need separate directories")
    tts_cache = TTSCache(cache_root, settings.public_base_url, providers.tts, providers.voices, os.environ.get("AUDIO_CDN_BASE", ""), private_audio)
    latency = LatencyTracker()
    svc = Service(
        store, cfg, lib,
        confirms_pro=entitlements.confirms if entitlements and not settings.manual_pro_pilot else None,
        manual_pro_expiry=entitlements.manual_pro_expiry if settings.manual_pro_pilot else None,
    )
    pipeline = VoicePipeline(providers, prompts, lib, tts_cache, cfg, latency)

    def finish_account_deletion(uid: str) -> None:
        if entitlements:
            try:
                entitlements.delete(uid)
                if settings.manual_pro_pilot:
                    entitlements.delete_manual_subscription(uid)
            except GoogleAPIError:
                raise HTTPException(503, "account deletion temporarily unavailable") from None
        if identity:
            delete_firebase_user(identity, uid)
        store.complete_account_deletion(uid)

    def sync_entitlement(uid: str) -> None:
        if entitlements and postgres:
            try:
                postgres.sync_entitlement(uid, lambda membership: entitlements.publish(uid, membership))
            except GoogleAPIError as exc:
                log.warning("Firestore entitlement sync will retry: %s", type(exc).__name__)

    def maintain_account_data() -> None:
        private_audio.prune()
        if postgres:
            postgres.prune_mfa()
            postgres.prune_budget_holds()
            for uid in postgres.pending_account_deletions():
                try:
                    finish_account_deletion(uid)
                except HTTPException:
                    log.warning("Firebase account deletion is awaiting retry")
            if entitlements and not settings.manual_pro_pilot:
                for uid in postgres.pending_entitlements():
                    sync_entitlement(uid)

    async def maintain_periodically() -> None:
        while True:
            try:
                await run_in_threadpool(maintain_account_data)
                if postgres and identity:
                    await deliver_billing_mail(postgres, settings, identity)
            except (OSError, OperationalError, PoolTimeout) as exc:
                log.warning("Account maintenance interrupted: %s", type(exc).__name__)
            await asyncio.sleep(30)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        missing = settings.missing_keys()
        if missing:
            log.warning("Fehlende Konfiguration (Mock-/Dev-Fallbacks aktiv):\n  - " + "\n  - ".join(missing))
        maintenance = None
        try:
            if identity and not os.environ.get("FIREBASE_AUTH_EMULATOR_HOST"):
                await run_in_threadpool(identity.credential.get_credential)
            if postgres:
                await run_in_threadpool(postgres.open)
                await run_in_threadpool(postgres.check)
                maintenance = asyncio.create_task(maintain_periodically())
            yield
        finally:
            if maintenance:
                maintenance.cancel()
                with suppress(asyncio.CancelledError):
                    await maintenance
            if postgres:
                postgres.close()
            if identity:
                firebase_admin.delete_app(identity)

    app = FastAPI(title="Learni API", version=VERSION, lifespan=lifespan, docs_url="/docs" if settings.is_dev else None, redoc_url=None, openapi_url="/openapi.json" if settings.is_dev else None)
    app.state.settings, app.state.cfg, app.state.store, app.state.svc = settings, cfg, store, svc
    app.state.providers, app.state.pipeline, app.state.latency, app.state.limiter = providers, pipeline, latency, _make_limiter(settings)
    app.state.local_auth = LocalAuthStore(settings.local_auth_db) if settings.allow_dev_auth else None
    app.state.identity = identity
    app.state.entitlements = entitlements
    app.state.email_mfa = EmailMFA(postgres, settings.email_mfa_secret) if identity and postgres else None
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", MFA_HEADER], max_age=600)

    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        details = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return JSONResponse({"detail": details}, status_code=422)

    @app.exception_handler(DeletedAccountError)
    async def _account_deleted(_: Request, exc: DeletedAccountError):
        return JSONResponse({"detail": "account_deleted"}, status_code=403)

    @app.exception_handler(GoogleAPIError)
    async def _firebase_failure(_: Request, exc: GoogleAPIError):
        log.warning("Firestore request failed: %s", type(exc).__name__)
        return JSONResponse({"detail": "subscription_service_unavailable"}, status_code=503)

    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    async def _database_unavailable(_: Request, exc: Exception):
        log.error("Database request failed: %s", type(exc).__name__)
        return JSONResponse({"detail": "database temporarily unavailable"}, status_code=503)

    User = Depends(current_user)
    FirebaseUser = Depends(firebase_user)
    DeletingUser = Depends(deleting_user)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "mock_providers": providers.mock_names, "version": VERSION}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        if postgres:
            postgres.check()
        return {"status": "ready"}

    @app.get("/v1/config")
    def get_config() -> dict[str, Any]:
        config = cfg.public()
        config["feature_flags"] = {**config["feature_flags"], "domain_account_mail": settings.smtp_configured, "rewarded_ad_ssv": bool(rewards), "rewarded_ad_available": bool(rewards) or settings.is_dev}
        return config

    @app.get("/v1/languages")
    def languages() -> list[dict[str, Any]]:
        return lib.languages

    @app.post("/v1/auth/sync")
    def auth_sync(body: M.AuthSyncRequest, request: Request, user: AuthUser = User) -> dict[str, Any]:
        enforce(request, user.user_id)
        svc.ensure_user(user.user_id, native_language=body.native_language, ui_language=body.ui_language, display_name=body.display_name)
        svc.set_region(user.user_id, body.region)
        return svc.state(user.user_id, "es")

    @app.post("/v1/auth/register")
    def auth_register(body: M.RegisterRequest, request: Request) -> dict[str, Any]:
        if not settings.allow_dev_auth:
            raise HTTPException(404, "not found")
        enforce(request, f"auth:{body.email.strip().lower()}")
        user_id = app.state.local_auth.register(body.email, body.password)
        return {"token": f"dev:{user_id}", "user_id": user_id}

    @app.post("/v1/auth/login")
    def auth_login(body: M.LoginRequest, request: Request) -> dict[str, Any]:
        if not settings.allow_dev_auth:
            raise HTTPException(404, "not found")
        enforce(request, f"auth:{body.email.strip().lower()}")
        user_id = app.state.local_auth.authenticate(body.email, body.password)
        if not user_id:
            raise HTTPException(401, "invalid_credentials")
        return {"token": f"dev:{user_id}", "user_id": user_id}

    register_account_mail_routes(app, settings, identity)

    def mfa_user(user: AuthUser = FirebaseUser) -> AuthUser:
        if app.state.email_mfa is None or user.is_dev:
            raise HTTPException(404, "not found")
        if not user.email or not user.email_verified:
            raise HTTPException(403, "email_not_verified")
        return user

    MfaUser = Depends(mfa_user)

    @app.post("/v1/auth/email-mfa/start")
    async def email_mfa_start(request: Request, user: AuthUser = MfaUser) -> dict[str, str]:
        limiter = request.app.state.limiter
        if not limiter.allow(user.user_id, "auth_mfa_start", 1 / 10, 5):
            raise HTTPException(429, "try again later", headers={"Retry-After": "60"})
        flow = app.state.email_mfa
        started = await run_in_threadpool(flow.start, user)
        if not started:
            raise HTTPException(429, "try again later", headers={"Retry-After": "60"})
        challenge, code = started
        if not await notify_account(settings, "auth.otp", {"email": user.email, "code": code}):
            await run_in_threadpool(flow.store.discard_mfa, user.user_id, challenge)
            raise HTTPException(503, "authentication temporarily unavailable")
        return {"status": "otp_required", "challenge_id": challenge}

    @app.post("/v1/auth/email-mfa/verify")
    def email_mfa_verify(body: M.EmailMFAVerifyRequest, request: Request, response: Response, user: AuthUser = MfaUser) -> dict[str, str]:
        if not request.app.state.limiter.allow(user.user_id, "auth_mfa_verify", 1 / 5, 8):
            raise HTTPException(429, "try again later", headers={"Retry-After": "30"})
        proof = app.state.email_mfa.verify(user, body.challenge_id, body.code)
        if not proof:
            raise HTTPException(401, "invalid_or_expired_code")
        response.headers["Cache-Control"] = "no-store"
        return {"session_proof": proof}

    def learning_user(user: AuthUser = User) -> AuthUser:
        if settings.manual_pro_pilot and svc.tier(user.user_id) != "pro":
            raise HTTPException(403, "pro_subscription_required")
        return user

    Learner = Depends(learning_user)

    @app.get("/v1/profile")
    def get_profile(request: Request, user: AuthUser = User) -> dict[str, Any]:
        enforce(request, user.user_id)
        return svc.profile_public(svc.ensure_user(user.user_id))

    @app.patch("/v1/profile")
    def patch_profile(body: M.ProfilePatch, request: Request, user: AuthUser = User) -> dict[str, Any]:
        enforce(request, user.user_id)
        profile = svc.patch_profile(user.user_id, body.model_dump(exclude_unset=True))
        if body.consents and body.consents.voice_processing is False:
            pipeline.buffer.clear(user.user_id)
        return profile

    @app.post("/v1/onboarding")
    def onboarding(body: M.OnboardingRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id)
        return svc.onboarding(user.user_id, body.model_dump())

    @app.get("/v1/state")
    def state(language: str, request: Request, user: AuthUser = User) -> dict[str, Any]:
        enforce(request, user.user_id)
        return svc.state(user.user_id, _lang(language))

    @app.get("/v1/plan")
    def plan(language: str, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id)
        return svc.plan(user.user_id, _lang(language))

    @app.post("/v1/exercises/next")
    def next_exercise(body: M.NextExerciseRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id, "exercise")
        res = svc.next_exercise(user.user_id, body.language)
        ex = res["exercise"]
        if ex["type"] in ("listen_pick", "flashcard", "speak_repeat"):  # vorab gerendertes CDN-Audio (scripts/prerender_audio)
            rel = tts_cache.find(body.language, ex["content"].get("target_text") or ex["prompt"]["say"], 1.0)
            if rel:
                ex["prompt"]["audio_url"] = tts_cache.url_for(rel)
        res["events"] += svc.budget_events(user.user_id) if body.mode == "conversation" else []
        return res

    @app.post("/v1/exercises/{exercise_id}/answer")
    def answer(exercise_id: str, body: M.AnswerRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id, "exercise")
        return {"events": svc.answer(user.user_id, exercise_id, body.language, body.answer, body.response_ms, body.pronunciation_score)}

    @app.post("/v1/lessons/complete")
    def lesson_complete(body: M.LessonCompleteRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id)
        svc.ensure_user(user.user_id)
        return {"events": svc.complete_lesson(user.user_id, body.language, body.mistakes, body.minutes)}

    @app.post("/v1/ads/rewarded")
    def rewarded(request: Request, language: str = "es", user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id)
        if rewards or not settings.is_dev:
            raise HTTPException(403, "server_verified_reward_required")
        svc.ensure_user(user.user_id)
        return {"events": svc.rewarded_ad(user.user_id, _lang(language))}

    @app.post("/v1/ads/rewarded/intent")
    def rewarded_intent(request: Request, language: str, user: AuthUser = Learner) -> dict[str, str]:
        enforce(request, user.user_id)
        if not rewards:
            raise HTTPException(503, "verified rewards unavailable")
        svc.ensure_user(user.user_id)
        if svc.tier(user.user_id) == "pro":
            raise HTTPException(409, "not applicable for pro")
        return {"ticket": rewards.ticket(user.user_id, _lang(language))}

    @app.post("/v1/ads/rewarded/status")
    def rewarded_status(body: M.RewardStatusRequest, request: Request, user: AuthUser = Learner) -> dict[str, str]:
        enforce(request, user.user_id)
        if not rewards or not postgres:
            raise HTTPException(503, "verified rewards unavailable")
        ticket = rewards.authenticate_ticket(body.ticket)
        if ticket.uid != user.user_id:
            raise HTTPException(404, "reward not found")
        granted = postgres.admob_reward_status(user.user_id, ticket.nonce)
        return {"status": "pending" if granted is None else "granted" if granted else "rejected"}

    @app.get("/v1/ads/rewarded/admob")
    def rewarded_callback(request: Request) -> dict[str, bool]:
        enforce(request, request.client.host if request.client else "unknown", "webhook")
        if not rewards:
            raise HTTPException(503, "verified rewards unavailable")
        ticket, transaction = rewards.verify_callback(request.scope["query_string"])
        if not store.account_deleted(ticket.uid):
            try:
                svc.rewarded_ad(ticket.uid, _lang(ticket.language), receipt=(transaction, ticket.nonce))
            except DomainError as exc:
                if exc.status not in {409, 429}:
                    raise
        return {"ok": True}

    def studio_snapshot(uid: str, language: str) -> dict[str, Any]:
        course = studio.courses.get(_lang(language))
        if not course:
            raise HTTPException(404, "No source-backed course available")
        profile = svc.ensure_user(uid)
        rows = store.select("studio_progress", user_id=uid, language=language)
        by_lesson = {row["lesson_id"]: row for row in rows}
        learning = svc.state(uid, language)["learning"]
        today = datetime.now(UTC).date()
        activities = {date.fromisoformat(row["day"]) for row in store.select("studio_activity", user_id=uid, language=language)}
        current = today if today in activities else today - timedelta(days=1)
        days = 0
        while current in activities:
            days += 1
            current -= timedelta(days=1)
        cap = studio_cap(uid)
        usage = store.get("usage_daily", user_id=uid, day=today.isoformat()) or {}
        return {
            "source": course["source"],
            "lessons": [
                lesson_public(lesson, by_lesson.get(lesson["id"], {}), profile["ui_language"], course["source"]["url"])
                for lesson in course["lessons"]
            ],
            "level": learning["level"],
            "xp": learning["xp"] + LESSON_XP * sum(bool(row.get("completed_day")) for row in rows),
            "hearts": learning["hearts"], "streak_days": max(learning["streak_days"], days),
            "spoken_turns": sum(row["spoken_turns"] for row in rows),
            "practice_focus": studio_feedback(rows), "turns_per_lesson": MIN_SPOKEN_TURNS,
            "credits": {"remaining": max(0, cap - int(usage.get("studio_credits", 0))), "limit": cap},
        }

    def studio_cap(uid: str) -> int:
        if settings.is_dev and not settings.manual_pro_pilot and providers.llm.is_mock:
            return 30
        return studio_paid_credits if svc.tier(uid) == "pro" else 0

    def debit_studio_credit(uid: str, day: str) -> None:
        if not store.spend_studio_credit(uid, day, studio_cap(uid)):
            raise HTTPException(402, "studio_credits_required")

    @asynccontextmanager
    async def provider_request(uid: str, seconds: int, *, debit_credit: bool, explanation: bool = False):
        tier = await run_in_threadpool(svc.tier, uid)
        membership = await run_in_threadpool(svc.membership, uid)
        hold = await run_in_threadpool(svc.budget.reserve, uid, tier, membership.get("regional_tier", "tier1"), seconds, explanation=explanation)
        if hold is None:
            raise HTTPException(429, "provider_budget_limited")
        usage = [0, 0.0]
        reserved_credit = False
        try:
            if debit_credit:
                await run_in_threadpool(debit_studio_credit, uid, hold.day)
                reserved_credit = True
            # Failed provider work can still be billed. Keep the estimate unless measured usage is known.
            usage[:] = [hold.seconds, hold.cents]
            yield usage
        finally:
            with CancelScope(shield=True):
                cents = float(usage[1])
                if settings.manual_pro_pilot and reserved_credit:
                    cents = max(cents, hold.cents)
                await run_in_threadpool(store.settle_usage, hold, int(usage[0]), cents)

    @app.get("/v1/studio")
    def studio_state(language: str, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id)
        return studio_snapshot(user.user_id, language)

    @app.get("/v1/studio/notes")
    def studio_notes(language: str, request: Request, user: AuthUser = Learner) -> list[dict[str, Any]]:
        enforce(request, user.user_id)
        rows = store.select("studio_notes", user_id=user.user_id, language=_lang(language))
        notes = [
            {"note_id": row["note_id"], "body": row["body"], "created_at": datetime.fromisoformat(row["created_at"]).astimezone(UTC).isoformat()}
            for row in rows
        ]
        return sorted(notes, key=lambda note: (note["created_at"], note["note_id"]), reverse=True)

    @app.post("/v1/studio/notes", status_code=201)
    def create_studio_note(body: M.StudioNoteRequest, request: Request, user: AuthUser = Learner) -> dict[str, str]:
        enforce(request, user.user_id)
        language = _lang(body.language)
        text = sanitize_user_text(body.body, 400).strip()
        if not text:
            raise HTTPException(422, "empty note")
        svc.ensure_user(user.user_id)
        note = {"note_id": str(uuid.uuid4()), "body": text, "created_at": datetime.now(UTC).isoformat()}
        if not store.save_studio_note({**note, "user_id": user.user_id, "language": language}, 80):
            raise HTTPException(409, "studio_note_limit_reached")
        return note

    @app.delete("/v1/studio/notes/{note_id}", status_code=204)
    def delete_studio_note(note_id: uuid.UUID, language: str, request: Request, user: AuthUser = Learner) -> Response:
        enforce(request, user.user_id)
        if not store.delete("studio_notes", user_id=user.user_id, language=_lang(language), note_id=str(note_id)):
            raise HTTPException(404, "unknown studio note")
        pipeline.buffer.clear(user.user_id)
        return Response(status_code=204)

    @app.post("/v1/studio/turn")
    async def studio_turn(body: M.StudioTurnRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        uid, language = user.user_id, _lang(body.language)
        enforce(request, uid, "voice")
        lesson = studio.find(language, body.lesson_id)
        if not lesson:
            raise HTTPException(404, "unknown studio lesson")
        profile = svc.ensure_user(uid)
        if body.audio_b64 and not profile["consents"].get("voice_processing"):
            raise HTTPException(403, "consent_required: voice_processing")
        if body.opening and (body.audio_b64 or body.text):
            raise HTTPException(422, "an opening does not take learner input")
        transcript = sanitize_user_text(body.text or "")
        audio, duration = await run_in_threadpool(prepare_audio, body.audio_b64, body.audio_mime, int(cfg.get("voice", "max_audio_seconds", default=30)))
        if not (body.opening or transcript or audio):
            raise HTTPException(422, "audio or text required")
        if await run_in_threadpool(svc.budget_events, uid):
            raise HTTPException(429, "studio_budget_limited")
        day = datetime.now(UTC).date().isoformat()
        tier = await run_in_threadpool(svc.tier, uid)
        tutor = svc.tutor_profile(uid, language)
        tutor["interests"] = [*tutor.get("interests", []), *[
            sanitize_user_text(str(value), 120) for value in (profile.get("interests") or {}).values() if value
        ]]
        async with provider_request(uid, math.ceil(duration) if audio else 3, debit_credit=True) as usage:
            result = await pipeline.turn(TurnInput(
                uid, language, svc.learner(uid, language)["level"], profile["ui_language"], tier,
                audio=audio, audio_seconds=duration, audio_mime="audio/wav",
                text="Begin the source-backed lesson." if body.opening else transcript, slow=body.slow,
                tutor_profile=tutor, premium_stt=tier == "pro", studio_lesson=lesson["id"],
                studio_context=lambda spoken: studio.context(language, lesson, spoken), studio_opening=body.opening,
                studio_memory=lambda spoken: learner_context(store, uid, language, lesson, spoken),
                voice_processing=bool(profile["consents"].get("voice_processing")),
            ))
            usage[:] = [math.ceil(result.seconds), result.cost_cents]
        turn = result.tutor_turn or {}
        if audio and result.transcript and turn and not turn.get("guard") and not result.cancelled and (user.is_dev or result.can_record_speech):
            # A saved observation needs both a real transcript and a validated tutor reply.
            store.record_studio_turn(uid, language, lesson["id"], day, turn.get("practice_focus"), matches_objective(lesson, result.transcript), MIN_SPOKEN_TURNS)
        return {
            "transcript": "" if body.opening else result.transcript,
            "caption": turn.get("say"), "translation": turn.get("translation"), "hint": turn.get("hint"),
            "test_mode": result.mock or bool(providers.mock_names),
            "audio": [event["payload"] for event in result.events if event["type"] == "avatar.speak" and event["payload"]["text"]],
            "state": await run_in_threadpool(studio_snapshot, uid, language),
        }

    @app.post("/v1/voice/turn")
    async def voice_turn(body: M.VoiceTurnRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id, "voice")
        prof = svc.ensure_user(user.user_id)
        if body.audio_b64 and not prof["consents"].get("voice_processing"):
            raise HTTPException(403, "consent_required: voice_processing")
        limited = await run_in_threadpool(svc.budget_events, user.user_id)
        if limited:  # Kill-Switch/Budget: sauberer Fallback auf gecachten Content, kein KI-Aufruf
            return {"transcript": "", "events": limited, "latency_ms": {}, "test_mode": bool(providers.mock_names)}
        tier = await run_in_threadpool(svc.tier, user.user_id)
        events: list[dict[str, Any]] = []
        if body.scenario_id:
            scen = pipeline.prompts.scenario(body.scenario_id)
            if not scen:
                raise HTTPException(404, "unknown scenario")
            if scen.get("pro_only") and not cfg.tier(tier)["roleplay"]:
                return {"transcript": "", "events": [ev("paywall.requested", {"trigger": "pro_feature"})], "latency_ms": {}, "test_mode": bool(providers.mock_names)}
        audio, duration = await run_in_threadpool(prepare_audio, body.audio_b64, body.audio_mime, int(cfg.get("voice", "max_audio_seconds", default=30)))
        if not audio and not body.text:
            raise HTTPException(422, "audio or text required")
        row = svc.learner(user.user_id, body.language)
        reference = None
        if body.exercise_id:
            issued = svc.store.get("issued_exercises", user_id=user.user_id, exercise_id=body.exercise_id)
            if issued and issued["type"] == "speak_repeat" and isinstance(issued.get("expected_answer"), str):
                reference = issued["expected_answer"]
        inp = TurnInput(user.user_id, body.language, row["level"], prof["ui_language"], tier, svc.membership(user.user_id).get("regional_tier", "tier1"),
                        audio, duration, "audio/wav", body.text, body.slow, reference, body.scenario_id, svc.tutor_profile(user.user_id, body.language),
                        premium_stt=tier == "pro", voice_processing=bool(prof["consents"].get("voice_processing")))
        async with provider_request(user.user_id, math.ceil(duration) if audio else 3, debit_credit=settings.manual_pro_pilot or not settings.is_dev) as usage:
            res = await pipeline.turn(inp)
            usage[:] = [math.ceil(res.seconds), res.cost_cents]
        events += res.events
        out: dict[str, Any] = {"transcript": res.transcript, "events": events, "latency_ms": res.latency_ms, "test_mode": res.mock or bool(providers.mock_names)}
        if res.pronunciation:
            out["pronunciation"] = res.pronunciation
        if res.tutor_turn and res.tutor_turn["exercise_type"] != "none":
            ex_id = "ex_llm_" + base64.urlsafe_b64encode(os.urandom(6)).decode().rstrip("=")
            out["tutor_turn"] = svc.issue_tutor_exercise(user.user_id, body.language, row["level"], res.tutor_turn, ex_id)
        return out

    @app.post("/v1/explain")
    async def explain(body: M.ExplainRequest, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        """Kurze Erklaerung eines Items in der UI-Sprache. Cache zuerst; LLM nur bei Cache-Miss und nur innerhalb des Budgets."""
        enforce(request, user.user_id, "exercise")
        prof = svc.ensure_user(user.user_id)
        found = lib.find_item(body.language, body.item_id)
        if not found:
            raise HTTPException(404, "unknown item")
        ui = prof["ui_language"]
        cached = store.get("explanations", language=body.language, ui_language=ui, item_id=body.item_id)
        if cached:
            return {"text": cached["text"], "cached": True, "test_mode": False}
        limited = await run_in_threadpool(svc.budget_events, user.user_id)
        if limited:
            return {"text": "", "cached": False, "test_mode": False, "events": limited}
        _, item = found
        row = svc.learner(user.user_id, body.language)
        vocab = sorted(lib.vocabulary_whitelist(body.language, row["level"]))
        system = pipeline.prompts.system_prompt(language=body.language, level=row["level"], ui_language=ui, tutor_profile=None,
                                                scenario_id=None, vocabulary=vocab,
                                                curriculum_context=curriculum_summary(lib, body.language, row["level"]),
                                                response_mode="explanation")
        ask = f"Erkläre das Wort oder die Wendung „{item['lemma']}“ ({item['translations'].get(ui) or item['translations']['en']}) in höchstens zwei kurzen Sätzen in der UI-Sprache {ui}."
        async with provider_request(user.user_id, 0, debit_credit=settings.manual_pro_pilot or not settings.is_dev, explanation=True) as usage:
            try:
                res = await providers.llm.complete(system, [{"role": "user", "content": wrap_user_text(ask)}], max_tokens=int(cfg.get("llm", "max_output_tokens", default=220)))
                text = validate_llm_turn(res.text)["say"]
            except (ProviderError, GuardrailError):
                raise HTTPException(503, "explanation unavailable") from None
            usage[:] = [0, res.cost_cents]
        if not res.mock:  # Mock-Antworten werden nie als Lerninhalt gespeichert
            store.upsert("explanations", {"language": body.language, "ui_language": ui, "item_id": body.item_id, "text": text[:600], "model": res.model, "created_at": datetime.now(UTC).isoformat()})
        return {"text": text, "cached": False, "test_mode": res.mock}

    @app.get("/v1/tutor-profile")
    def get_tutor_profile(language: str, request: Request, user: AuthUser = Learner) -> dict[str, Any]:
        enforce(request, user.user_id)
        return svc.tutor_profile(user.user_id, _lang(language))

    @app.delete("/v1/tutor-profile", status_code=204)
    def del_tutor_profile(language: str, request: Request, user: AuthUser = User) -> Response:
        enforce(request, user.user_id)
        language = _lang(language)
        svc.delete_tutor_profile(user.user_id, language)
        store.delete("studio_notes", user_id=user.user_id, language=language)
        pipeline.buffer.clear(user.user_id)
        return Response(status_code=204)

    @app.get("/v1/export")
    def export(request: Request, user: AuthUser = User) -> dict[str, Any]:
        enforce(request, user.user_id)
        return svc.export(user.user_id)

    @app.delete("/v1/account", status_code=204)
    def delete_account(request: Request, body: M.AppleRevocation | None = None, user: AuthUser = DeletingUser) -> Response:
        enforce(request, user.user_id)
        if not user.is_dev and not store.account_deleted(user.user_id):
            if time.time() - user.auth_time > 300:
                raise HTTPException(403, "recent_sign_in_required")
            if user.apple_linked:
                if body is None:
                    raise HTTPException(403, "apple_authorization_required")
                id_token = request.headers["authorization"].partition(" ")[2].strip()
                revoke_apple_token(settings.firebase_web_api_key, id_token, body.token, body.token_type)
        try:
            store.purge_account(user.user_id, lambda: private_audio.clear(user.user_id))
        except OSError:
            raise HTTPException(503, "account deletion temporarily unavailable") from None
        pipeline.buffer.clear(user.user_id)
        if app.state.local_auth:
            app.state.local_auth.remove(user.user_id)
        finish_account_deletion(user.user_id)
        return Response(status_code=204)

    @app.post("/v1/analytics/events", status_code=202)
    def analytics(body: M.AnalyticsEvent, request: Request, user: AuthUser = User) -> Response:
        enforce(request, user.user_id)
        if body.name in {"purchase", "trial_start", "trial_converted"}:
            # Accept older clients' envelopes. Financial events are recorded by billing webhooks.
            return Response(status_code=202)
        prof = svc.ensure_user(user.user_id)
        if prof["consents"].get("analytics"):
            store.insert("analytics_events", {"user_id": user.user_id, "name": body.name, "language": body.language, "props": body.props,
                                              "tier": svc.tier(user.user_id), "ts": datetime.now(UTC).isoformat()})
        return Response(status_code=202)

    register_billing_routes(app, settings, svc, identity, sync_entitlement)

    @app.post("/v1/dev/membership")
    def dev_membership(body: M.DevMembership, request: Request, user: AuthUser = User) -> dict[str, Any]:
        if not settings.allow_dev_auth:
            raise HTTPException(404, "not found")
        svc.ensure_user(user.user_id)
        svc.set_membership(user.user_id, body.tier, "active", trial=False, source="dev-sandbox")
        return svc.state(user.user_id, "es")

    @app.get("/v1/audio/{path:path}")
    def audio(path: str) -> FileResponse:
        p = tts_cache.resolve(path)
        if not p:
            raise HTTPException(404, "not found")
        return FileResponse(p, media_type="audio/mpeg" if p.suffix == ".mp3" else "audio/wav", headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.get("/v1/private-audio/{name}")
    def personal_audio(name: str, user: AuthUser = Learner) -> Response:
        data = private_audio.read(user.user_id, name)
        if data is None:
            raise HTTPException(404, "not found")
        return Response(data, media_type="audio/mpeg" if name.endswith(".mp3") else "audio/wav",
                        headers={"Cache-Control": "private, no-store"})

    @app.get("/v1/internal/latency")
    def latency_stats(request: Request, user: AuthUser = User) -> dict[str, Any]:
        if not settings.allow_dev_auth:
            raise HTTPException(404, "not found")
        return latency.snapshot()

    def _lang(code: str) -> str:
        if not lib.language(code):
            raise HTTPException(404, "unknown language")
        return code

    return app


def _make_limiter(settings: Settings):
    if settings.redis_url:
        try:
            import redis  # optionale Abhaengigkeit: pip install 'learni-api[redis]'
            return RedisRateLimiter(redis.Redis.from_url(settings.redis_url, socket_timeout=0.3, socket_connect_timeout=0.3))
        except ImportError:
            log.warning("REDIS_URL gesetzt, aber Paket 'redis' fehlt -> lokaler Rate-Limiter")
    return RateLimiter()
