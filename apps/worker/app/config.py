"""Worker settings loaded from environment variables (zero hardcoded secrets)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production"]


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: AppEnv = "development"
    worker_id: str = "gadap-worker-local"
    database_url: str = ""

    # Multi-tenant local sandbox root
    studio_storage_root: str = "./tmp/studio"
    max_brand_disk_bytes: int = 536_870_912  # 512 MiB per brand
    max_upload_bytes: int = 104_857_600  # 100 MiB per media file
    max_video_duration_seconds: float = 180.0
    orphan_temp_max_age_seconds: int = 3600

    # Media binaries & strict per-stage timeouts
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    ffprobe_timeout_seconds: int = 15
    tts_timeout_seconds: int = 60
    whisper_timeout_seconds: int = 120
    ffmpeg_timeout_seconds: int = 180

    # Proactive health & Meta Graph API
    worker_heartbeat_timeout_seconds: int = 600
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_graph_api_version: str = "v21.0"
    meta_fallback_zip_after_minutes: int = 30

    # Cloudflare R2 durable persistence
    r2_account_id: str = ""
    r2_bucket_name: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_endpoint: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def storage_root_path(self) -> Path:
        return Path(self.studio_storage_root).resolve()
