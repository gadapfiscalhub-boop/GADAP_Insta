"""PostgreSQL RLS-enforced repository implementation (Marco 3.5).

Every user-scoped operation runs inside `rls_cursor` under
`SET LOCAL ROLE authenticated` with real JWT claims propagated from
`current_rls_claims` — never bypassing RLS with `service_role`.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime
from typing import Any
from uuid import UUID

from app.core.db import current_rls_claims, rls_cursor
from app.core.logging_sanitizer import sanitize_metadata


def _row_to_dict(cur: Any, row: tuple[Any, ...] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    cols = [desc[0] for desc in cur.description]
    return dict(zip(cols, row, strict=True))


def _rows_to_dicts(cur: Any, rows: list[tuple[Any, ...]]) -> list[dict[str, Any]]:
    cols = [desc[0] for desc in cur.description]
    return [dict(zip(cols, row, strict=True)) for row in rows]


class PostgresPlatformRepository:
    """Real Supabase/PostgreSQL adapter enforcing ENABLE + FORCE ROW LEVEL SECURITY."""

    def __init__(self, database_url: str, *, conn_override: Any | None = None) -> None:
        self.database_url = database_url
        self._conn_override = conn_override

    @contextmanager
    def _cursor(self) -> Any:
        claims = current_rls_claims.get()
        if claims is None:
            raise RuntimeError("RLS JWT claims missing in ContextVar for Postgres operation")
        with rls_cursor(self.database_url, claims, conn_override=self._conn_override) as cur:
            yield cur

    # -- Core auth, brands & audit ----------------------------------------------
    def get_user_profile(self, user_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.user_profiles WHERE id = %s;",
                (str(user_id),),
            )
            return _row_to_dict(cur, cur.fetchone())

    def list_user_memberships(self, user_id: UUID) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT m.*, row_to_json(bp) AS brand
                  FROM public.brand_memberships m
                  JOIN public.brand_profiles bp ON bp.id = m.brand_profile_id
                 WHERE m.user_id = %s
                   AND m.status = 'ACTIVE';
                """,
                (str(user_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def list_organizations(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.organizations ORDER BY created_at DESC;")
            return _rows_to_dicts(cur, cur.fetchall())

    def list_brands(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.brand_profiles ORDER BY display_name ASC;")
            return _rows_to_dicts(cur, cur.fetchall())

    def get_brand(self, brand_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.brand_profiles WHERE id = %s;", (str(brand_id),))
            return _row_to_dict(cur, cur.fetchone())

    def append_audit_log(
        self,
        *,
        actor_user_id: UUID | None,
        actor_role: str | None,
        brand_profile_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        http_status: int | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        safe_meta = sanitize_metadata(metadata or {})
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.audit_logs (
                  actor_user_id, actor_role, brand_profile_id, action,
                  resource_type, resource_id, http_status, ip_address, user_agent, metadata
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                RETURNING *;
                """,
                (
                    str(actor_user_id) if actor_user_id else None,
                    actor_role,
                    str(brand_profile_id) if brand_profile_id else None,
                    action,
                    resource_type,
                    resource_id,
                    http_status,
                    ip_address,
                    user_agent,
                    json.dumps(safe_meta),
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def list_audit_logs(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.audit_logs ORDER BY created_at DESC LIMIT %s;",
                (max(1, min(limit, 500)),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def list_lgpd_consents(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM public.lgpd_consents
                 WHERE brand_profile_id = %s
                 ORDER BY accepted_at DESC;
                """,
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def consume_budget_cap_atomic(
        self,
        *,
        brand_profile_id: UUID,
        kind: str,
        event_utc: datetime,
    ) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.consume_brand_budget_cap(%s, %s, %s);",
                (str(brand_profile_id), kind, event_utc),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    # -- Phase 4: Style sheets, seasons, episodes, content items, agents, jobs --
    def create_style_sheet(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.brand_style_sheets (
                  brand_profile_id, name, style_sheet_json, style_sheet_hash,
                  reference_media_keys, is_active, created_by
                ) VALUES (%s, %s, %s::jsonb, %s, %s::jsonb, %s, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    data["name"],
                    json.dumps(data["style_sheet_json"]),
                    data["style_sheet_hash"],
                    json.dumps(data.get("reference_media_keys", [])),
                    bool(data.get("is_active", True)),
                    str(data["created_by"]) if data.get("created_by") else None,
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def list_style_sheets(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM public.brand_style_sheets
                 WHERE brand_profile_id = %s
                 ORDER BY updated_at DESC;
                """,
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def create_season(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.seasons (
                  brand_profile_id, title, season_number, bible_markdown,
                  anchored_visual_refs, created_by
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    data["title"],
                    int(data.get("season_number", 1)),
                    data.get("bible_markdown", ""),
                    json.dumps(data.get("anchored_visual_refs", [])),
                    str(data["created_by"]) if data.get("created_by") else None,
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def create_episode(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.episodes (
                  brand_profile_id, season_id, episode_number, title,
                  recap_text, cliffhanger_text, chained_publish_order
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    str(data["season_id"]),
                    int(data["episode_number"]),
                    data["title"],
                    data.get("recap_text", ""),
                    data.get("cliffhanger_text", ""),
                    int(data.get("chained_publish_order", data["episode_number"])),
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def create_content_item(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.content_items (
                  brand_profile_id, season_id, episode_id, format, title,
                  script_body, caption_body, crop_safe_zone_config,
                  style_sheet_id, style_sheet_hash, requires_voice_or_image_consent,
                  created_by
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    str(data["season_id"]) if data.get("season_id") else None,
                    str(data["episode_id"]) if data.get("episode_id") else None,
                    data["format"],
                    data["title"],
                    data.get("script_body", ""),
                    data.get("caption_body", ""),
                    json.dumps(data.get("crop_safe_zone_config", {})),
                    str(data["style_sheet_id"]) if data.get("style_sheet_id") else None,
                    data.get("style_sheet_hash"),
                    bool(data.get("requires_voice_or_image_consent", False)),
                    str(data["created_by"]) if data.get("created_by") else None,
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def get_content_item(self, item_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.content_items WHERE id = %s;", (str(item_id),))
            return _row_to_dict(cur, cur.fetchone())

    def update_content_item_raw(
        self,
        item_id: UUID,
        *,
        expected_version: int,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        allowed_cols = (
            "title",
            "script_body",
            "caption_body",
            "format",
            "crop_safe_zone_config",
            "style_sheet_id",
            "style_sheet_hash",
            "status",
            "snapshot_hash",
            "editorial_approved_by",
            "editorial_approved_at",
            "final_approved_by",
            "final_approved_at",
            "requires_voice_or_image_consent",
            "is_archived",
        )
        assignments = ["version = %s"]
        params: list[Any] = [expected_version]
        for key in allowed_cols:
            if key not in updates:
                continue
            val = updates[key]
            if key == "crop_safe_zone_config":
                assignments.append(f"{key} = %s::jsonb")
                params.append(json.dumps(val))
            else:
                assignments.append(f"{key} = %s")
                params.append(str(val) if isinstance(val, UUID) else val)
        params.append(str(item_id))

        sql = f"UPDATE public.content_items SET {', '.join(assignments)} WHERE id = %s RETURNING *;"
        with self._cursor() as cur:
            cur.execute(sql, params)
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def create_render_job(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.render_jobs (
                  brand_profile_id, content_item_id, job_tier, snapshot_hash,
                  content_version, status, requested_by
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    str(data["content_item_id"]),
                    data["job_tier"],
                    data.get("snapshot_hash"),
                    int(data["content_version"]),
                    data.get("status", "QUEUED"),
                    str(data["requested_by"]) if data.get("requested_by") else None,
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def create_agent_run(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.agent_runs (
                  brand_profile_id, content_item_id, agent_code, prompt_text,
                  output_payload, qa_passed, token_input_count, token_output_count,
                  internal_cost_cents, technical_logs, executed_by
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    str(data["content_item_id"]),
                    data["agent_code"],
                    data.get("prompt_text", ""),
                    json.dumps(data.get("output_payload", {})),
                    data.get("qa_passed"),
                    int(data.get("token_input_count", 0)),
                    int(data.get("token_output_count", 0)),
                    int(data.get("internal_cost_cents", 0)),
                    data.get("technical_logs"),
                    str(data["executed_by"]) if data.get("executed_by") else None,
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    # -- Phase 5: Schedules, media assets, render cancellation & heartbeats -----
    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.publication_schedules (
                  brand_profile_id, content_item_id, scheduled_at_utc,
                  status, idempotency_key, snapshot_hash, created_by
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    str(data["brand_profile_id"]),
                    str(data["content_item_id"]),
                    data["scheduled_at_utc"],
                    data.get("status", "SCHEDULED"),
                    data["idempotency_key"],
                    data["snapshot_hash"],
                    str(data["created_by"]) if data.get("created_by") else None,
                ),
            )
            row = _row_to_dict(cur, cur.fetchone())
            assert row is not None
            return row

    def get_schedule(self, schedule_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.publication_schedules WHERE id = %s;",
                (str(schedule_id),),
            )
            return _row_to_dict(cur, cur.fetchone())

    def list_schedules(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM public.publication_schedules
                 WHERE brand_profile_id = %s
                 ORDER BY scheduled_at_utc ASC;
                """,
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def get_render_job(self, job_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.render_jobs WHERE id = %s;", (str(job_id),))
            return _row_to_dict(cur, cur.fetchone())

    def cancel_render_job(self, job_id: UUID, reason: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE public.render_jobs
                   SET status = 'CANCELLED',
                       cancel_reason = %s,
                       cancelled_at = now(),
                       updated_at = now()
                 WHERE id = %s
                   AND status IN ('QUEUED', 'RUNNING')
                RETURNING *;
                """,
                (reason, str(job_id)),
            )
            row = _row_to_dict(cur, cur.fetchone())
            if row is not None:
                return row
            cur.execute("SELECT * FROM public.render_jobs WHERE id = %s;", (str(job_id),))
            return _row_to_dict(cur, cur.fetchone())

    def get_media_asset(self, asset_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.media_assets WHERE id = %s;", (str(asset_id),))
            return _row_to_dict(cur, cur.fetchone())

    def list_heartbeats(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT * FROM public.health_heartbeats ORDER BY service_name ASC;")
            return _rows_to_dicts(cur, cur.fetchall())

    # -- Phase 6: Billing & Masked Client Portal SECURITY DEFINER RPCs ----------
    def list_billing_periods(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM public.billing_periods
                 WHERE brand_profile_id = %s::uuid
                 ORDER BY billing_month DESC;
                """,
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def get_billing_period(self, period_id: UUID) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.billing_periods WHERE id = %s::uuid;",
                (str(period_id),),
            )
            return _row_to_dict(cur, cur.fetchone())

    def consolidate_billing_period(
        self, period_id: UUID, closed_by: UUID
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE public.billing_periods
                   SET status = 'CONSOLIDATED',
                       closed_at = now(),
                       closed_by = %s::uuid,
                       updated_at = now()
                 WHERE id = %s::uuid
                   AND status = 'ESTIMATED'
                RETURNING *;
                """,
                (str(closed_by), str(period_id)),
            )
            return _row_to_dict(cur, cur.fetchone())

    def get_client_portal_billing_periods(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.get_client_portal_billing_periods(%s::uuid);",
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def get_client_portal_billing_items(
        self, brand_profile_id: UUID, billing_month: str
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.get_client_portal_billing_items(%s::uuid, %s::date);",
                (str(brand_profile_id), billing_month),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def get_client_portal_content_items(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.get_client_portal_content_items(%s::uuid);",
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def get_client_portal_notifications(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM public.get_client_portal_notifications(%s::uuid);",
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def list_notifications(
        self, brand_profile_id: UUID, *, client_only: bool = False
    ) -> list[dict[str, Any]]:
        if client_only:
            return self.get_client_portal_notifications(brand_profile_id)
        with self._cursor() as cur:
            cur.execute(
                """
                SELECT * FROM public.notifications
                 WHERE brand_profile_id = %s::uuid
                 ORDER BY created_at DESC;
                """,
                (str(brand_profile_id),),
            )
            return _rows_to_dicts(cur, cur.fetchall())

    def mark_notification_read(
        self, notification_id: UUID, brand_profile_id: UUID
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                """
                UPDATE public.notifications
                   SET read_at = coalesce(read_at, now())
                 WHERE id = %s::uuid
                   AND brand_profile_id = %s::uuid
                RETURNING *;
                """,
                (str(notification_id), str(brand_profile_id)),
            )
            return _row_to_dict(cur, cur.fetchone())
