"""Application configuration loaded from .env without hardcoding secrets."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or root .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "InvoiceFlow AI"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api"

    # Database
    database_url: str = (
        "postgresql+psycopg2://invoiceflow:invoiceflow@localhost:5432/invoiceflow"
    )

    # Auth & Security
    jwt_secret_key: str = "change-me-in-production-super-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    field_encryption_key: str = ""
    rate_limit_per_minute: int = 120
    max_upload_size_bytes: int = 20 * 1024 * 1024  # 20 MB

    # LLM Provider & Model Routing (read from .env)
    llm_provider: str = "gemini"
    llm_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_model: str = ""
    llm_model_fast: str = ""
    llm_model_strong: str = "gemini-3.5-flash"

    @property
    def resolved_llm_api_key(self) -> str:
        """Return LLM_API_KEY or provider-specific key from .env."""
        if self.llm_api_key:
            return self.llm_api_key
        p = self.llm_provider.lower().strip()
        if p == "gemini":
            return self.gemini_api_key
        if p == "openai":
            return self.openai_api_key
        if p == "anthropic":
            return self.anthropic_api_key
        return ""

    @property
    def resolved_model_fast(self) -> str:
        """Return LLM_MODEL_FAST or LLM_MODEL from .env."""
        m = self.llm_model_fast or self.llm_model or "gemini-3.5-flash-lite"
        if m == "gemini-2.5-flash":
            return "gemini-3.5-flash-lite"
        return m
    llm_escalation_threshold: float = 0.80
    ollama_base_url: str = "http://localhost:11434"
    usd_to_inr_rate: float = 85.0

    # Storage & Exports
    upload_dir: str = "./uploads"
    export_dir: str = "../exports"

    # Default Decision Thresholds (paise for money)
    default_confidence_threshold: float = 0.85
    default_anomaly_threshold: float = 0.65
    default_max_auto_approve_paise: int = 10000000  # ₹1,00,000.00
    default_po_tolerance_pct: float = 5.0
    manual_invoice_cost_paise: int = 15000  # ₹150.00 saved per auto-processed invoice

    # Optional Integrations
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""

    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_redirect_uri: str = "http://localhost:8000/api/integrations/zoho/callback"

    tally_http_url: str = "http://localhost:9000"

    whatsapp_verify_token: str = ""
    whatsapp_api_token: str = ""
    whatsapp_phone_number_id: str = ""

    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""

    # GSP (GST Suvidha Provider) — Live GSTIN, E-Invoice IRP & GSTR-2B Sync
    gsp_provider: str = "sandbox"  # "sandbox" | "http"
    gsp_base_url: str = ""
    gsp_client_id: str = ""
    gsp_client_secret: str = ""
    gsp_gstin: str = ""

    # Google OAuth2 & Notifications
    google_client_id: str = ""
    google_client_secret: str = ""
    slack_webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""

    # Langfuse Observability
    langfuse_host: str = "http://langfuse:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def upload_path(self) -> Path:
        """Return resolved upload directory path."""
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def export_path(self) -> Path:
        """Return resolved export directory path."""
        path = Path(self.export_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
