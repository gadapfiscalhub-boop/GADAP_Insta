"""Least-privilege Worker queue adapters (PostgreSQL `app_worker.*` + InMemory)."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID, uuid4


@dataclass(frozen=True)
class ClaimedRenderJob:
    job_id: UUID
    brand_profile_id: UUID
    content_item_id: UUID
    job_tier: str
    snapshot_hash: str | None
    content_version: int
    content_format: str
    title: str
    script_body: str
    caption_body: str
    style_sheet_id: UUID | None
    style_sheet_hash: str | None
    style_sheet_json: dict[str, Any] | None
    requires_voice_or_image_consent: bool
    has_active_lgpd: bool


@dataclass(frozen=True)
class JobValidationState:
    job_status: str
    cancel_reason: str | None
    current_version: int
    current_snapshot_hash: str | None
    is_archived: bool
    requires_voice_or_image_consent: bool
    has_active_lgpd: bool
    is_valid: bool


@dataclass(frozen=True)
class ClaimedPublication:
    schedule_id: UUID
    brand_profile_id: UUID
    brand_timezone: str
    content_item_id: UUID
    content_format: str
    title: str
    caption_body: str
    scheduled_at_utc: datetime
    idempotency_key: str
    snapshot_hash: str
    first_failed_at: datetime | None
    meta_vault_secret_ref: str | None
    meta_token_expires_at: datetime | None


class WorkerQueue(Protocol):
    def claim_next_render_job(self, worker_id: str) -> ClaimedRenderJob | None: ...
    def check_render_job_valid(self, job_id: UUID) -> JobValidationState | None: ...
    def complete_render_job(
        self,
        *,
        job_id: UUID,
        r2_key: str,
        retention_class: str,
        expires_at: datetime,
        detected_mime: str,
        file_size_bytes: int,
        duration_seconds: float | None,
        codec: str | None,
        width: int | None,
        height: int | None,
        sha256_checksum: str,
        public_manifest: dict[str, Any],
        technical_logs: str,
    ) -> UUID: ...
    def fail_or_cancel_render_job(
        self,
        *,
        job_id: UUID,
        status: str,
        reason: str,
        technical_logs: str,
    ) -> bool: ...
    def upsert_worker_heartbeat(
        self,
        *,
        service_name: str,
        consecutive_failures: int,
        last_error: str | None,
        metadata: dict[str, Any],
    ) -> None: ...
    def claim_due_publications(
        self, *, now_utc: datetime, limit: int = 10
    ) -> list[ClaimedPublication]: ...
    def finalize_publication(
        self,
        *,
        schedule_id: UUID,
        status: str,
        external_id: str | None,
        error_code: str | None,
        first_failed_at: datetime | None,
        fallback_zip_asset_id: UUID | None,
    ) -> bool: ...


class PostgresWorkerQueue:
    """Calls strictly `app_worker.*` SECURITY DEFINER RPCs (zero direct table bypass)."""

    def __init__(self, database_url: str, *, conn_override: Any | None = None) -> None:
        self.database_url = database_url
        self._conn_override = conn_override

    def _exec(self, sql: str, params: tuple[Any, ...], *, fetch: str = "one") -> Any:
        if self._conn_override is not None:
            with self._conn_override.cursor() as cur:
                cur.execute(sql, params)
                if fetch == "all":
                    return cur.fetchall()
                if fetch == "none":
                    return None
                return cur.fetchone()

        import psycopg

        with psycopg.connect(self.database_url, autocommit=False) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                result: Any
                if fetch == "all":
                    result = cur.fetchall()
                elif fetch == "none":
                    result = None
                else:
                    result = cur.fetchone()
            conn.commit()
            return result

    def claim_next_render_job(self, worker_id: str) -> ClaimedRenderJob | None:
        row = self._exec("SELECT * FROM app_worker.claim_next_render_job(%s);", (worker_id,))
        if not row:
            return None
        return ClaimedRenderJob(
            job_id=row[0],
            brand_profile_id=row[1],
            content_item_id=row[2],
            job_tier=str(row[3]),
            snapshot_hash=row[4],
            content_version=int(row[5]),
            content_format=str(row[6]),
            title=str(row[7]),
            script_body=str(row[8]),
            caption_body=str(row[9]),
            style_sheet_id=row[10],
            style_sheet_hash=row[11],
            style_sheet_json=row[12] if isinstance(row[12], dict) else None,
            requires_voice_or_image_consent=bool(row[13]),
            has_active_lgpd=bool(row[14]),
        )

    def check_render_job_valid(self, job_id: UUID) -> JobValidationState | None:
        row = self._exec("SELECT * FROM app_worker.check_render_job_valid(%s);", (str(job_id),))
        if not row:
            return None
        return JobValidationState(
            job_status=str(row[0]),
            cancel_reason=row[1],
            current_version=int(row[2]),
            current_snapshot_hash=row[3],
            is_archived=bool(row[4]),
            requires_voice_or_image_consent=bool(row[5]),
            has_active_lgpd=bool(row[6]),
            is_valid=bool(row[7]),
        )

    def complete_render_job(
        self,
        *,
        job_id: UUID,
        r2_key: str,
        retention_class: str,
        expires_at: datetime,
        detected_mime: str,
        file_size_bytes: int,
        duration_seconds: float | None,
        codec: str | None,
        width: int | None,
        height: int | None,
        sha256_checksum: str,
        public_manifest: dict[str, Any],
        technical_logs: str,
    ) -> UUID:
        row = self._exec(
            """
            SELECT app_worker.complete_render_job(
              %s::uuid, %s, %s::public.retention_class, %s::timestamptz,
              %s, %s::bigint, %s::numeric, %s, %s::integer, %s::integer,
              %s, %s::jsonb, %s
            );
            """,
            (
                str(job_id),
                r2_key,
                retention_class,
                expires_at,
                detected_mime,
                file_size_bytes,
                duration_seconds,
                codec,
                width,
                height,
                sha256_checksum,
                json.dumps(public_manifest),
                technical_logs,
            ),
        )
        assert row is not None
        return UUID(str(row[0]))

    def fail_or_cancel_render_job(
        self,
        *,
        job_id: UUID,
        status: str,
        reason: str,
        technical_logs: str,
    ) -> bool:
        row = self._exec(
            "SELECT app_worker.fail_or_cancel_render_job("
            "%s::uuid, %s::public.render_job_status, %s, %s);",
            (str(job_id), status, reason, technical_logs),
        )
        return bool(row[0]) if row else False

    def upsert_worker_heartbeat(
        self,
        *,
        service_name: str,
        consecutive_failures: int,
        last_error: str | None,
        metadata: dict[str, Any],
    ) -> None:
        self._exec(
            "SELECT app_worker.upsert_worker_heartbeat(%s, %s, %s, %s::jsonb);",
            (service_name, consecutive_failures, last_error, json.dumps(metadata)),
            fetch="none",
        )

    def claim_due_publications(
        self, *, now_utc: datetime, limit: int = 10
    ) -> list[ClaimedPublication]:
        rows = self._exec(
            "SELECT * FROM app_worker.claim_due_publications(%s, %s);",
            (now_utc, limit),
            fetch="all",
        )
        return [
            ClaimedPublication(
                schedule_id=row[0],
                brand_profile_id=row[1],
                brand_timezone=str(row[2]),
                content_item_id=row[3],
                content_format=str(row[4]),
                title=str(row[5]),
                caption_body=str(row[6]),
                scheduled_at_utc=row[7],
                idempotency_key=str(row[8]),
                snapshot_hash=str(row[9]),
                first_failed_at=row[10],
                meta_vault_secret_ref=row[11],
                meta_token_expires_at=row[12],
            )
            for row in rows
        ]

    def finalize_publication(
        self,
        *,
        schedule_id: UUID,
        status: str,
        external_id: str | None,
        error_code: str | None,
        first_failed_at: datetime | None,
        fallback_zip_asset_id: UUID | None,
    ) -> bool:
        row = self._exec(
            """
            SELECT app_worker.finalize_publication(
              %s::uuid, %s::public.schedule_status, %s, %s, %s::timestamptz, %s::uuid
            );
            """,
            (
                str(schedule_id),
                status,
                external_id,
                error_code,
                first_failed_at,
                str(fallback_zip_asset_id) if fallback_zip_asset_id else None,
            ),
        )
        return bool(row[0]) if row else False


class InMemoryWorkerQueue:
    """Offline queue mirroring `app_worker.*` semantics for deterministic tests."""

    def __init__(self) -> None:
        self.render_jobs: dict[UUID, dict[str, Any]] = {}
        self.content_items: dict[UUID, dict[str, Any]] = {}
        self.lgpd_active_brands: set[UUID] = set()
        self.media_assets: dict[UUID, dict[str, Any]] = {}
        self.schedules: dict[UUID, dict[str, Any]] = {}
        self.heartbeats: dict[str, dict[str, Any]] = {}
        self.audit_logs: list[dict[str, Any]] = []

    def claim_next_render_job(self, worker_id: str) -> ClaimedRenderJob | None:
        del worker_id
        for job in self.render_jobs.values():
            if job["status"] == "QUEUED":
                job["status"] = "RUNNING"
                item = self.content_items[job["content_item_id"]]
                return ClaimedRenderJob(
                    job_id=job["id"],
                    brand_profile_id=job["brand_profile_id"],
                    content_item_id=job["content_item_id"],
                    job_tier=job["job_tier"],
                    snapshot_hash=job.get("snapshot_hash"),
                    content_version=int(job["content_version"]),
                    content_format=item["format"],
                    title=item["title"],
                    script_body=item.get("script_body", ""),
                    caption_body=item.get("caption_body", ""),
                    style_sheet_id=item.get("style_sheet_id"),
                    style_sheet_hash=item.get("style_sheet_hash"),
                    style_sheet_json=copy.deepcopy(item.get("style_sheet_json")),
                    requires_voice_or_image_consent=bool(
                        item.get("requires_voice_or_image_consent", False)
                    ),
                    has_active_lgpd=job["brand_profile_id"] in self.lgpd_active_brands,
                )
        return None

    def check_render_job_valid(self, job_id: UUID) -> JobValidationState | None:
        job = self.render_jobs.get(job_id)
        if not job:
            return None
        item = self.content_items[job["content_item_id"]]
        has_lgpd = job["brand_profile_id"] in self.lgpd_active_brands
        req_lgpd = bool(item.get("requires_voice_or_image_consent", False))
        valid = (
            job["status"] == "RUNNING"
            and not bool(item.get("is_archived", False))
            and int(item["version"]) == int(job["content_version"])
            and (
                job.get("snapshot_hash") is None
                or item.get("snapshot_hash") == job.get("snapshot_hash")
            )
            and (not req_lgpd or has_lgpd)
        )
        return JobValidationState(
            job_status=job["status"],
            cancel_reason=job.get("cancel_reason"),
            current_version=int(item["version"]),
            current_snapshot_hash=item.get("snapshot_hash"),
            is_archived=bool(item.get("is_archived", False)),
            requires_voice_or_image_consent=req_lgpd,
            has_active_lgpd=has_lgpd,
            is_valid=valid,
        )

    def complete_render_job(
        self,
        *,
        job_id: UUID,
        r2_key: str,
        retention_class: str,
        expires_at: datetime,
        detected_mime: str,
        file_size_bytes: int,
        duration_seconds: float | None,
        codec: str | None,
        width: int | None,
        height: int | None,
        sha256_checksum: str,
        public_manifest: dict[str, Any],
        technical_logs: str,
    ) -> UUID:
        job = self.render_jobs[job_id]
        state = self.check_render_job_valid(job_id)
        if state is None or not state.is_valid:
            raise RuntimeError("zombie job rejected")
        asset_id = uuid4()
        self.media_assets[asset_id] = {
            "id": asset_id,
            "brand_profile_id": job["brand_profile_id"],
            "content_item_id": job["content_item_id"],
            "r2_key": r2_key,
            "retention_class": retention_class,
            "expires_at": expires_at,
            "detected_mime": detected_mime,
            "file_size_bytes": file_size_bytes,
            "duration_seconds": duration_seconds,
            "codec": codec,
            "width": width,
            "height": height,
            "sha256_checksum": sha256_checksum,
            "public_manifest": copy.deepcopy(public_manifest),
        }
        job["status"] = "COMPLETED"
        job["output_media_asset_id"] = asset_id
        job["technical_logs"] = technical_logs
        self.audit_logs.append(
            {
                "actor_role": "WORKER",
                "action": "render_job.completed",
                "resource_id": str(job_id),
                "brand_profile_id": job["brand_profile_id"],
            }
        )
        return asset_id

    def fail_or_cancel_render_job(
        self,
        *,
        job_id: UUID,
        status: str,
        reason: str,
        technical_logs: str,
    ) -> bool:
        job = self.render_jobs.get(job_id)
        if not job:
            return False
        job["status"] = status
        job["cancel_reason"] = reason if status == "CANCELLED" else None
        job["technical_logs"] = technical_logs
        self.audit_logs.append(
            {
                "actor_role": "WORKER",
                "action": f"render_job.{status.lower()}",
                "resource_id": str(job_id),
                "reason": reason,
            }
        )
        return True

    def upsert_worker_heartbeat(
        self,
        *,
        service_name: str,
        consecutive_failures: int,
        last_error: str | None,
        metadata: dict[str, Any],
    ) -> None:
        self.heartbeats[service_name] = {
            "service_name": service_name,
            "last_heartbeat_at": datetime.now(UTC),
            "consecutive_failures": consecutive_failures,
            "last_error": last_error,
            "metadata": copy.deepcopy(metadata),
        }

    def claim_due_publications(
        self, *, now_utc: datetime, limit: int = 10
    ) -> list[ClaimedPublication]:
        claimed: list[ClaimedPublication] = []
        for sched in self.schedules.values():
            if len(claimed) >= limit:
                break
            if sched["status"] == "SCHEDULED" and sched["scheduled_at_utc"] <= now_utc:
                sched["status"] = "PUBLISHING"
                item = self.content_items[sched["content_item_id"]]
                claimed.append(
                    ClaimedPublication(
                        schedule_id=sched["id"],
                        brand_profile_id=sched["brand_profile_id"],
                        brand_timezone=sched.get("brand_timezone", "America/Sao_Paulo"),
                        content_item_id=sched["content_item_id"],
                        content_format=item["format"],
                        title=item["title"],
                        caption_body=item.get("caption_body", ""),
                        scheduled_at_utc=sched["scheduled_at_utc"],
                        idempotency_key=sched["idempotency_key"],
                        snapshot_hash=sched["snapshot_hash"],
                        first_failed_at=sched.get("first_failed_at"),
                        meta_vault_secret_ref=sched.get("meta_vault_secret_ref"),
                        meta_token_expires_at=sched.get("meta_token_expires_at"),
                    )
                )
        return claimed

    def finalize_publication(
        self,
        *,
        schedule_id: UUID,
        status: str,
        external_id: str | None,
        error_code: str | None,
        first_failed_at: datetime | None,
        fallback_zip_asset_id: UUID | None,
    ) -> bool:
        sched = self.schedules.get(schedule_id)
        if not sched:
            return False
        sched["status"] = status
        if external_id is not None:
            sched["published_external_id"] = external_id
        sched["last_error_code"] = error_code
        if first_failed_at is not None and sched.get("first_failed_at") is None:
            sched["first_failed_at"] = first_failed_at
        if fallback_zip_asset_id is not None:
            sched["fallback_zip_asset_id"] = fallback_zip_asset_id
        self.audit_logs.append(
            {
                "actor_role": "WORKER",
                "action": f"publication.{status.lower()}",
                "resource_id": str(schedule_id),
            }
        )
        return True
