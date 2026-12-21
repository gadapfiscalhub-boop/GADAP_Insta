"""Publication dispatcher: Meta Graph API (prod only) + 30-minute `.ZIP` fallback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from app.config import WorkerSettings
from app.db_queue import ClaimedPublication, WorkerQueue
from app.fallback_zip import create_fallback_zip_package
from app.meta_publisher import (
    MetaEnvironmentBlockedError,
    MetaGraphPublisher,
    MetaPublishError,
)
from app.r2_client import R2Uploader, build_brand_r2_key
from app.storage import BrandStorageSandbox

DispatchOutcome = Literal["PUBLISHED", "RETRY_SCHEDULED", "FAILED_FALLBACK", "BLOCKED_NON_PROD"]


@dataclass(frozen=True)
class DispatchResult:
    schedule_id: UUID
    outcome: DispatchOutcome
    external_id: str | None = None
    fallback_r2_key: str | None = None
    error_code: str | None = None


class PublicationDispatcher:
    """Dispatches due publications with idempotency & automatic 30-min `.ZIP` fallback."""

    def __init__(
        self,
        *,
        settings: WorkerSettings,
        queue: WorkerQueue,
        storage: BrandStorageSandbox,
        meta_publisher: MetaGraphPublisher,
        r2: R2Uploader,
    ) -> None:
        self.settings = settings
        self.queue = queue
        self.storage = storage
        self.meta_publisher = meta_publisher
        self.r2 = r2

    def dispatch_due(
        self, *, now_utc: datetime | None = None, limit: int = 10
    ) -> list[DispatchResult]:
        ts = now_utc or datetime.now(UTC)
        items = self.queue.claim_due_publications(now_utc=ts, limit=limit)
        return [self.dispatch_one(item, now_utc=ts) for item in items]

    def dispatch_one(
        self,
        pub: ClaimedPublication,
        *,
        now_utc: datetime | None = None,
        access_token: str = "",
        media_url: str = "",
    ) -> DispatchResult:
        ts = now_utc or datetime.now(UTC)
        try:
            res = self.meta_publisher.publish_media(
                app_env=self.settings.app_env,
                idempotency_key=pub.idempotency_key,
                content_format=pub.content_format,
                caption=pub.caption_body,
                media_url=media_url,
                access_token=access_token,
            )
            self.queue.finalize_publication(
                schedule_id=pub.schedule_id,
                status="PUBLISHED",
                external_id=res.external_id,
                error_code=None,
                first_failed_at=None,
                fallback_zip_asset_id=None,
            )
            return DispatchResult(
                schedule_id=pub.schedule_id,
                outcome="PUBLISHED",
                external_id=res.external_id,
            )
        except MetaEnvironmentBlockedError:
            self.queue.finalize_publication(
                schedule_id=pub.schedule_id,
                status="SCHEDULED",
                external_id=None,
                error_code="blocked_non_production",
                first_failed_at=None,
                fallback_zip_asset_id=None,
            )
            return DispatchResult(
                schedule_id=pub.schedule_id,
                outcome="BLOCKED_NON_PROD",
                error_code="blocked_non_production",
            )
        except MetaPublishError as exc:
            first_fail = pub.first_failed_at or ts
            elapsed = ts - first_fail
            threshold = timedelta(minutes=max(1, self.settings.meta_fallback_zip_after_minutes))
            if elapsed >= threshold:
                zip_name = f"fallback_{pub.schedule_id}.zip"
                zip_path = self.storage.resolve_brand_path(
                    pub.brand_profile_id, "exports", zip_name
                )
                create_fallback_zip_package(
                    output_zip_path=zip_path,
                    content_title=pub.title,
                    content_format=pub.content_format,
                    caption_body=pub.caption_body,
                    scheduled_at_utc=pub.scheduled_at_utc.isoformat(),
                    brand_timezone=pub.brand_timezone,
                )
                r2_key = build_brand_r2_key(pub.brand_profile_id, "fallbacks", zip_name)
                self.r2.upload_file(
                    brand_profile_id=pub.brand_profile_id,
                    r2_key=r2_key,
                    local_path=zip_path,
                    content_type="application/zip",
                    retention_class="FINAL_PACKAGE_24M",
                )
                self.queue.finalize_publication(
                    schedule_id=pub.schedule_id,
                    status="FAILED_FALLBACK",
                    external_id=None,
                    error_code=str(exc)[:120],
                    first_failed_at=first_fail,
                    fallback_zip_asset_id=None,
                )
                return DispatchResult(
                    schedule_id=pub.schedule_id,
                    outcome="FAILED_FALLBACK",
                    fallback_r2_key=r2_key,
                    error_code=str(exc)[:120],
                )

            self.queue.finalize_publication(
                schedule_id=pub.schedule_id,
                status="SCHEDULED",
                external_id=None,
                error_code=str(exc)[:120],
                first_failed_at=first_fail,
                fallback_zip_asset_id=None,
            )
            return DispatchResult(
                schedule_id=pub.schedule_id,
                outcome="RETRY_SCHEDULED",
                error_code=str(exc)[:120],
            )
