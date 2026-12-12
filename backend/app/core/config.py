"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with local-development defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "InvoiceFlow AI"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api"
    demo_mode: bool = False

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
    max_upload_size_bytes: int = 15 * 1024 * 1024  # 15 MB

    # LLM Provider & Model Routing ("gemini" | "openai" | "anthropic" | "ollama")
    llm_provider: str = "gemini"
    llm_model: str = "gemini-2.5-flash"
    llm_strong_model: str = "gemini-2.5-pro"
    llm_escalation_threshold: float = 0.80
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Storage & Exports
    upload_dir: str = "./uploads"
    export_dir: str = "../exports"

    # Default Decision Thresholds
    default_confidence_threshold: float = 0.85
    default_anomaly_threshold: float = 0.65
    default_max_auto_approve_amount: float = 100000.0
    default_po_tolerance_pct: float = 5.0

    # Integrations (OAuth / IMAP / WhatsApp)
    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_redirect_uri: str = "http://localhost:8000/api/integrations/zoho/callback"
    tally_http_url: str = "http://localhost:9000"
    whatsapp_verify_token: str = "invoiceflow-wa-verify"
    stripe_secret_key: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""

    # Langfuse Observability
    langfuse_host: str = "http://langfuse:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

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
