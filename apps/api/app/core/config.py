"""Application settings loaded from environment variables (never hardcoded secrets)."""

from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production"]
EmailTransportDriver = Literal[
    "smtp_tls",
    "microsoft_graph_oauth2",
    "api_transactional",
    "memory",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: AppEnv = "development"
    app_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_anon_key: str = ""
    supabase_secret_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""
    database_url: str = ""

    email_transport: EmailTransportDriver = "smtp_tls"
    super_admin_test_email: str = ""
    email_from_address: str = "no-reply@gadapstudio.local"
    email_from_name: str = "GADAP Studio"

    smtp_host: str = "smtp.zoho.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_app_password: str = ""
    smtp_use_tls: bool = True

    ms_graph_tenant_id: str = ""
    ms_graph_client_id: str = ""
    ms_graph_client_secret: str = ""
    ms_graph_sender_upn: str = ""

    email_api_provider: str = ""
    email_api_key: str = ""

    # Cloudflare R2 (TTL strictly 5-15 min: 300-900 seconds)
    r2_account_id: str = ""
    r2_bucket_name: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_endpoint: str = ""
    r2_presigned_url_ttl_seconds: int = 600

    # Server-side Fernet vault key for optional OAuth tokens (Drive/OneDrive/Meta)
    token_encryption_key: str = ""

    # Public APIs caching & proactive health alerts
    public_api_failure_alert_threshold: int = 3
    public_api_cache_ttl_seconds: int = 86400
    worker_heartbeat_timeout_seconds: int = 600

    # Meta Graph API (blocked outside production; 30-min fallback .ZIP)
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_graph_api_version: str = "v21.0"
    meta_fallback_zip_after_minutes: int = 30

    cors_origins: str = "http://localhost:3000"

    @property
    def effective_supabase_public_key(self) -> str:
        return self.supabase_publishable_key or self.supabase_anon_key

    @property
    def effective_supabase_secret_key(self) -> str:
        return self.supabase_secret_key or self.supabase_service_role_key

    @property
    def effective_supabase_jwks_url(self) -> str:
        if self.supabase_jwks_url.strip():
            return self.supabase_jwks_url.strip()
        if self.supabase_url.strip():
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
