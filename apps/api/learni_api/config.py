"""Konfiguration: Env-Variablen (Secrets) + remote_config.json (Werte, A/B-testbar)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

PKG_DIR = Path(__file__).parent
REPO_ROOT = PKG_DIR.parent.parent.parent


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _flag(name: str, default: bool) -> bool | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return None
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _ids(name: str) -> frozenset[str]:
    return frozenset(value for part in _env(name).split(",") if (value := part.strip()))


@dataclass
class Settings:
    app_env: str = "dev"
    public_base_url: str = "http://localhost:8000"
    cors_origins: list[str] = field(default_factory=list)
    firebase_project_id: str = ""
    firestore_database_id: str = ""
    firebase_web_api_key: str = field(default="", repr=False)
    database_url: str = field(default="", repr=False)
    email_mfa_secret: str = field(default="", repr=False)
    private_audio_dir: Path | None = None
    redis_url: str = field(default="", repr=False)
    manual_pro_pilot: bool = False
    pilot_daily_budget_cents: int = 0
    pilot_credit_reserve_cents: int = 0
    pilot_global_budget_cents: int = 0
    llm_provider: str = "foundry"
    foundry_api_key: str = field(default="", repr=False)
    foundry_model_endpoint: str = ""
    foundry_model_deployment: str = ""
    foundry_project_endpoint: str = ""
    foundry_agent_endpoint: str = ""
    foundry_agent_name: str = ""
    foundry_agent_version: str = ""
    groq_api_key: str = field(default="", repr=False)
    elevenlabs_api_key: str = field(default="", repr=False)
    azure_speech_key: str = field(default="", repr=False)
    azure_speech_region: str = "westeurope"
    tts_provider: str = "auto"
    piper_cmd: str = ""
    piper_model_dir: str = ""
    revenuecat_webhook_secret: str = field(default="", repr=False)
    revenuecat_app_ids: frozenset[str] = frozenset()
    revenuecat_entitlement_ids: frozenset[str] = frozenset()
    revenuecat_product_ids: frozenset[str] = frozenset()
    stripe_webhook_secret: str = field(default="", repr=False)
    stripe_price_ids: frozenset[str] = frozenset()
    admob_reward_unit_ids: frozenset[str] = frozenset()
    admob_reward_secret: str = field(default="", repr=False)
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_password: str = field(default="", repr=False)
    smtp_sender: str = ""
    n8n_base_url: str = "https://n8n.reglerproductions.com"
    n8n_webhook_secret: str = field(default="", repr=False)
    learni_brevo_sender_email: str = ""
    content_dir: Path = REPO_ROOT / "content"
    local_auth_db: Path = REPO_ROOT / "var" / "learni_local_users.json"
    flag_overrides: dict[str, bool] = field(default_factory=dict)

    @property
    def is_dev(self) -> bool:
        return self.app_env == "dev"

    @property
    def smtp_configured(self) -> bool:
        return bool(
            self.smtp_host and self.smtp_username and self.smtp_password
            and self.smtp_sender.lower().endswith("@reglerproductions.com")
            and self.smtp_port in {465, 587}
        )

    @property
    def allow_dev_auth(self) -> bool:
        return self.is_dev and not self.firebase_project_id and not self.database_url

    @property
    def allow_draft_content(self) -> bool:
        """Draft-Content nur im Testmodus (nie in prod)."""
        return self.app_env != "prod"

    @property
    def foundry_configured(self) -> bool:
        return self.llm_provider == "foundry" and bool(
            (self.foundry_model_endpoint and self.foundry_model_deployment and self.foundry_api_key)
            or (self.foundry_project_endpoint and self.foundry_agent_name)
        )

    @classmethod
    def from_env(cls) -> Settings:
        app_env = _env("APP_ENV", "dev")
        flags = {}
        for key in ("bot_protection", "captcha", "login_rate_limits"):
            v = _flag("FLAG_" + key.upper(), False)
            if v is not None:
                flags[key] = v
        return cls(
            app_env=app_env,
            public_base_url=_env("PUBLIC_BASE_URL", "http://localhost:8000"),
            cors_origins=[o for o in _env("CORS_ORIGINS").split(",") if o],
            firebase_project_id=_env("FIREBASE_PROJECT_ID"),
            firestore_database_id=_env("FIRESTORE_DATABASE_ID", "" if app_env == "dev" else "(default)"),
            firebase_web_api_key=_env("FIREBASE_WEB_API_KEY"),
            database_url=_env("DATABASE_URL"),
            email_mfa_secret=_env("EMAIL_MFA_SECRET"),
            private_audio_dir=Path(private_audio) if (private_audio := _env("PRIVATE_AUDIO_DIR")) else None,
            redis_url=_env("REDIS_URL"),
            manual_pro_pilot=_flag("MANUAL_PRO_PILOT", False) is True,
            pilot_daily_budget_cents=int(_env("PILOT_DAILY_BUDGET_CENTS", "0")),
            pilot_credit_reserve_cents=int(_env("PILOT_CREDIT_RESERVE_CENTS", "0")),
            pilot_global_budget_cents=int(_env("PILOT_GLOBAL_BUDGET_CENTS", "0")),
            llm_provider=_env("LLM_PROVIDER", "foundry").lower(),
            foundry_api_key=_env("FOUNDRY_API_KEY"),
            foundry_model_endpoint=_env("FOUNDRY_MODEL_ENDPOINT"),
            foundry_model_deployment=_env("FOUNDRY_MODEL_DEPLOYMENT"),
            foundry_project_endpoint=_env("FOUNDRY_PROJECT_ENDPOINT"),
            foundry_agent_endpoint=_env("FOUNDRY_AGENT_ENDPOINT"),
            foundry_agent_name=_env("FOUNDRY_AGENT_NAME"),
            foundry_agent_version=_env("FOUNDRY_AGENT_VERSION"),
            groq_api_key=_env("GROQ_API_KEY"),
            elevenlabs_api_key=_env("ELEVENLABS_API_KEY"),
            azure_speech_key=_env("AZURE_SPEECH_KEY"),
            azure_speech_region=_env("AZURE_SPEECH_REGION", "westeurope"),
            tts_provider=_env("TTS_PROVIDER", "auto"),
            piper_cmd=_env("PIPER_CMD"),
            piper_model_dir=_env("PIPER_MODEL_DIR"),
            revenuecat_webhook_secret=_env("REVENUECAT_WEBHOOK_SECRET"),
            revenuecat_app_ids=_ids("REVENUECAT_APP_IDS"),
            revenuecat_entitlement_ids=_ids("REVENUECAT_ENTITLEMENT_IDS"),
            revenuecat_product_ids=_ids("REVENUECAT_PRODUCT_IDS"),
            stripe_webhook_secret=_env("STRIPE_WEBHOOK_SECRET"),
            stripe_price_ids=_ids("STRIPE_PRICE_IDS"),
            admob_reward_unit_ids=_ids("ADMOB_REWARD_UNIT_IDS"),
            admob_reward_secret=_env("ADMOB_REWARD_SECRET"),
            smtp_host=_env("LEARNI_SMTP_HOST"),
            smtp_port=int(_env("LEARNI_SMTP_PORT", "465")),
            smtp_username=_env("LEARNI_SMTP_USERNAME"),
            smtp_password=_env("LEARNI_SMTP_PASSWORD"),
            smtp_sender=_env("LEARNI_SMTP_SENDER"),
            n8n_base_url=_env("N8N_BASE_URL", "https://n8n.reglerproductions.com"),
            n8n_webhook_secret=_env("N8N_WEBHOOK_SECRET"),
            learni_brevo_sender_email=_env("LEARNI_BREVO_SENDER_EMAIL"),
            content_dir=Path(_env("CONTENT_DIR") or REPO_ROOT / "content"),
            local_auth_db=Path(_env("LOCAL_AUTH_DB") or str(REPO_ROOT / "var" / "learni_local_users.json")),
            flag_overrides=flags,
        )

    def validate_account_config(self, *, database_injected: bool = False) -> None:
        if self.app_env not in {"dev", "prod"}:
            raise RuntimeError("APP_ENV must be dev or prod")
        if self.manual_pro_pilot:
            if not self.firebase_project_id:
                raise RuntimeError("The manual Pro pilot requires Firebase")
            if not 0 < self.pilot_credit_reserve_cents <= self.pilot_daily_budget_cents <= self.pilot_global_budget_cents:
                raise RuntimeError("The pilot needs positive, ordered credit, daily and global budget amounts")
            if not self.is_dev and not all((self.foundry_model_endpoint, self.foundry_model_deployment, self.foundry_api_key)):
                raise RuntimeError("Configure the GPT-6 Luna Foundry deployment for the live pilot")
            if self.stripe_webhook_secret or self.revenuecat_webhook_secret or self.admob_reward_secret:
                raise RuntimeError("Disable payment and reward webhooks for the manual Pro pilot")
        if self.database_url and not self.firebase_project_id and not database_injected:
            raise RuntimeError("PostgreSQL account storage requires Firebase authentication")
        if not self.is_dev:
            if os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") or os.environ.get("FIRESTORE_EMULATOR_HOST"):
                raise RuntimeError("Firebase emulators require APP_ENV=dev")
            if not self.firebase_project_id or not self.private_audio_dir:
                raise RuntimeError("FIREBASE_PROJECT_ID and PRIVATE_AUDIO_DIR are required")
            if not self.public_base_url.startswith("https://"):
                raise RuntimeError("PUBLIC_BASE_URL must use HTTPS")
            if self.manual_pro_pilot and not self.smtp_configured:
                raise RuntimeError("The live pilot requires authenticated reglerproductions.com SMTP")
            if not self.smtp_configured and not all((self.n8n_base_url, self.n8n_webhook_secret, self.learni_brevo_sender_email)):
                raise RuntimeError("Configure the Learni verification-code mail delivery")
        if self.firebase_project_id and (not (self.database_url or database_injected) or len(self.email_mfa_secret) < 32):
            raise RuntimeError("Firebase requires PostgreSQL and an EMAIL_MFA_SECRET of at least 32 characters")

    def missing_keys(self) -> list[str]:
        """Klare Warnliste beim Start (kein Absturz, Mocks springen ein)."""
        checks = {
            "LLM_PROVIDER=foundry / FOUNDRY_PROJECT_ENDPOINT / FOUNDRY_AGENT_NAME (Foundry → Mock-Tutor)": (
                self.llm_provider == "mock" or self.foundry_configured
            ),
            "GROQ_API_KEY or ELEVENLABS_API_KEY (STT -> Mock-STT)": self.groq_api_key or self.elevenlabs_api_key or (self.manual_pro_pilot and self.azure_speech_key),
            "AZURE_SPEECH_KEY (TTS/Aussprache -> lokaler/Mock-TTS)": self.azure_speech_key,
            "REVENUECAT_WEBHOOK_SECRET (Webhook deaktiviert)": self.revenuecat_webhook_secret,
        }
        return [k for k, ok in checks.items() if not ok]


@lru_cache(maxsize=1)
def _remote_defaults() -> dict[str, Any]:
    return json.loads((PKG_DIR / "remote_config.json").read_text(encoding="utf-8"))


class RemoteConfig:
    """Werte aus remote_config.json; `flag_overrides` (Env) schlagen die Datei."""

    def __init__(self, settings: Settings, data: dict[str, Any] | None = None):
        self.data: dict[str, Any] = json.loads(json.dumps(data or _remote_defaults()))
        self.data["feature_flags"].update(settings.flag_overrides)
        if settings.manual_pro_pilot:
            self.data["feature_flags"]["manual_pro_pilot"] = True
            self.data["voice"]["max_audio_seconds"] = 20
            self.data["pro"]["cost_cents_per_day"] = settings.pilot_daily_budget_cents
            self.data["global_cost_kill_switch_cents_per_day"] = settings.pilot_global_budget_cents
            self.data["costs"]["turn_reserve_cents"] = settings.pilot_credit_reserve_cents
            self.data["costs"]["explanation_reserve_cents"] = settings.pilot_credit_reserve_cents

    def get(self, *path: str, default: Any = None) -> Any:
        cur: Any = self.data
        for p in path:
            if not isinstance(cur, dict) or p not in cur:
                return default
            cur = cur[p]
        return cur

    def tier(self, tier: str) -> dict[str, Any]:
        return self.data["pro" if tier == "pro" else "free"]

    def flag(self, name: str) -> bool:
        return bool(self.data["feature_flags"].get(name, False))

    def public(self) -> dict[str, Any]:
        """Nur Werte, die der Client kennen darf (keine Kostenlimits)."""
        d = self.data
        return {
            "version": d["version"],
            "pricing": d["pricing"],
            "free": {k: d["free"][k] for k in ("max_hearts", "heart_regen_minutes", "roleplay", "ads", "ai_seconds_per_day")},
            "pro": {k: d["pro"][k] for k in ("max_hearts", "roleplay", "ads", "ai_seconds_per_day")},
            "voice": d["voice"],
            "feature_flags": d["feature_flags"],
        }
