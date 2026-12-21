"""Repository protocol and implementations (InMemory + PostgreSQL RLS)."""

from __future__ import annotations

import copy
import re
import threading
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from app.core.logging_sanitizer import sanitize_metadata

CNPJ_RE = re.compile(r"^[A-Z0-9]{14}$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def utcnow() -> datetime:
    return datetime.now(UTC)


def brand_local_month_iso(event_utc: datetime, tz_name: str) -> str:
    local_dt = event_utc.astimezone(ZoneInfo(tz_name))
    return local_dt.replace(day=1).date().isoformat()


class OptimisticConflictError(Exception):
    """Raised when expected_version does not match current persisted version."""


class PlatformRepository(Protocol):
    # Users & memberships
    def get_user_profile(self, user_id: UUID) -> dict[str, Any] | None: ...
    def get_user_by_email(self, email: str) -> dict[str, Any] | None: ...
    def upsert_user_profile(
        self,
        *,
        user_id: UUID,
        full_name: str,
        email: str,
        is_super_admin: bool = False,
        status: str = "ACTIVE",
    ) -> dict[str, Any]: ...
    def list_super_admins(self) -> list[dict[str, Any]]: ...
    def set_super_admin(self, user_id: UUID, is_super_admin: bool) -> dict[str, Any] | None: ...
    def mark_mfa_enrolled(self, user_id: UUID) -> dict[str, Any] | None: ...
    def list_user_memberships(self, user_id: UUID) -> list[dict[str, Any]]: ...
    def upsert_brand_membership(
        self,
        *,
        brand_profile_id: UUID,
        user_id: UUID,
        role: str,
        invited_by: UUID | None = None,
    ) -> dict[str, Any]: ...

    # Organizations & brands
    def list_organizations(self) -> list[dict[str, Any]]: ...
    def get_organization(self, org_id: UUID) -> dict[str, Any] | None: ...
    def create_organization(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_organization(self, org_id: UUID, data: dict[str, Any]) -> dict[str, Any] | None: ...
    def list_brands(self) -> list[dict[str, Any]]: ...
    def get_brand(self, brand_id: UUID) -> dict[str, Any] | None: ...
    def create_brand(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_brand(self, brand_id: UUID, updates: dict[str, Any]) -> dict[str, Any] | None: ...

    # Pricing rules, monthly budget cap & billing preservation
    def list_pricing_rules(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def upsert_pricing_rule(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_monthly_usage(
        self, brand_profile_id: UUID, usage_month: str
    ) -> dict[str, Any]: ...
    def consume_budget_cap_atomic(
        self,
        *,
        brand_profile_id: UUID,
        kind: str,
        event_utc: datetime,
    ) -> dict[str, Any]: ...
    def create_billing_period(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_billing_period(self, period_id: UUID) -> dict[str, Any] | None: ...
    def get_billing_period_by_month(
        self, brand_profile_id: UUID, billing_month: str
    ) -> dict[str, Any] | None: ...
    def list_billing_periods(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def upsert_billing_item(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_billing_items(
        self, brand_profile_id: UUID, billing_month: str
    ) -> list[dict[str, Any]]: ...
    def consolidate_billing_period(
        self, period_id: UUID, closed_by: UUID
    ) -> dict[str, Any] | None: ...
    def get_client_portal_billing_periods(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]: ...
    def get_client_portal_billing_items(
        self, brand_profile_id: UUID, billing_month: str
    ) -> list[dict[str, Any]]: ...
    def get_client_portal_content_items(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]: ...
    def get_client_portal_notifications(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]: ...

    # LGPD consents & anonymization
    def list_lgpd_consents(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def create_lgpd_consent(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def anonymize_user_pii(
        self, user_id: UUID, brand_profile_id: UUID
    ) -> dict[str, Any] | None: ...

    # Integrations (vault_secret_ref only — never plaintext OAuth tokens)
    def list_brand_integrations(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def get_brand_integration(
        self, brand_profile_id: UUID, provider: str
    ) -> dict[str, Any] | None: ...
    def upsert_brand_integration(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def revoke_brand_integration(
        self, brand_profile_id: UUID, provider: str
    ) -> dict[str, Any] | None: ...
    def revoke_all_brand_integrations(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...

    # Schedules & render jobs (for clean offboarding cascade & Calendar)
    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_schedule(self, schedule_id: UUID) -> dict[str, Any] | None: ...
    def update_schedule(
        self, schedule_id: UUID, updates: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    def list_schedules(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def cancel_future_schedules(self, brand_profile_id: UUID) -> int: ...
    def create_render_job(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_render_job(self, job_id: UUID) -> dict[str, Any] | None: ...
    def cancel_render_job(self, job_id: UUID, reason: str) -> dict[str, Any] | None: ...
    def list_render_jobs(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def cancel_active_render_jobs(self, brand_profile_id: UUID, reason: str) -> int: ...
    def create_media_asset(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_media_asset(self, asset_id: UUID) -> dict[str, Any] | None: ...
    def list_media_assets(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...

    # Notifications (client_visible defaults to False)
    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_notifications(
        self, brand_profile_id: UUID, *, client_only: bool = False
    ) -> list[dict[str, Any]]: ...
    def mark_notification_read(
        self, notification_id: UUID, brand_profile_id: UUID
    ) -> dict[str, Any] | None: ...

    # Public API cache & health heartbeats
    def get_api_cache(self, cache_key: str) -> dict[str, Any] | None: ...
    def set_api_cache(
        self,
        *,
        cache_key: str,
        provider: str,
        payload: Any,
        ttl_seconds: int,
    ) -> dict[str, Any]: ...
    def record_provider_success(self, service_name: str) -> dict[str, Any]: ...
    def record_provider_failure(self, service_name: str, error_msg: str) -> dict[str, Any]: ...
    def get_heartbeat(self, service_name: str) -> dict[str, Any] | None: ...
    def list_heartbeats(self) -> list[dict[str, Any]]: ...

    # Phase 4: Style sheets, seasons, episodes, content items & agent runs
    def list_style_sheets(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def get_style_sheet(self, sheet_id: UUID) -> dict[str, Any] | None: ...
    def create_style_sheet(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_style_sheet(
        self, sheet_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    def list_seasons(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def get_season(self, season_id: UUID) -> dict[str, Any] | None: ...
    def create_season(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_season(
        self, season_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    def list_episodes(self, season_id: UUID) -> list[dict[str, Any]]: ...
    def get_episode(self, episode_id: UUID) -> dict[str, Any] | None: ...
    def create_episode(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_episode(
        self, episode_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    def list_content_items(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def get_content_item(self, item_id: UUID) -> dict[str, Any] | None: ...
    def create_content_item(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_content_item(
        self, item_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    def list_render_jobs_for_item(self, content_item_id: UUID) -> list[dict[str, Any]]: ...
    def create_agent_run(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_agent_runs(self, content_item_id: UUID) -> list[dict[str, Any]]: ...

    # Invites (SHA-256 token_hash only)
    def create_invite(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_invite(self, invite_id: UUID) -> dict[str, Any] | None: ...
    def get_invite_by_hash(self, token_hash: str) -> dict[str, Any] | None: ...
    def list_invites(self, *, brand_profile_id: UUID | None = None) -> list[dict[str, Any]]: ...
    def mark_invite_used(self, invite_id: UUID) -> dict[str, Any] | None: ...
    def revoke_invite(self, invite_id: UUID) -> dict[str, Any] | None: ...

    # Immutable audit_logs (append-only)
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
    ) -> dict[str, Any]: ...
    def list_audit_logs(self, *, limit: int = 100) -> list[dict[str, Any]]: ...

    # Session revocation (Kill Switch)
    def revoke_sessions(
        self,
        *,
        scope: str,
        revoked_after_ts: int,
        user_id: UUID | None = None,
        brand_profile_id: UUID | None = None,
    ) -> None: ...
    def is_session_revoked(
        self,
        *,
        user_id: UUID,
        brand_profile_ids: list[UUID],
        token_iat: int,
    ) -> bool: ...

    # Email Hub
    def list_email_domains(self) -> list[dict[str, Any]]: ...
    def create_email_domain(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_email_templates(self) -> list[dict[str, Any]]: ...
    def get_email_template(self, template_key: str) -> dict[str, Any] | None: ...
    def create_email_template(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_email_suppressions(self) -> list[dict[str, Any]]: ...
    def is_email_suppressed(self, email: str) -> bool: ...
    def create_email_suppression(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def delete_email_suppression(self, suppression_id: UUID) -> bool: ...
    def get_email_queue_by_idempotency_key(self, key: str) -> dict[str, Any] | None: ...
    def create_email_queue_entry(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def update_email_queue_entry(
        self, entry_id: UUID, updates: dict[str, Any]
    ) -> dict[str, Any] | None: ...
    def list_email_queue(self, *, limit: int = 100) -> list[dict[str, Any]]: ...


class InMemoryPlatformRepository:
    """Thread-safe-enough single-process repository for tests & local preview."""

    def __init__(self) -> None:
        self.users: dict[UUID, dict[str, Any]] = {}
        self.organizations: dict[UUID, dict[str, Any]] = {}
        self.brands: dict[UUID, dict[str, Any]] = {}
        self.memberships: dict[tuple[UUID, UUID], dict[str, Any]] = {}
        self.invites: dict[UUID, dict[str, Any]] = {}
        self._audit_logs: list[dict[str, Any]] = []
        self._audit_seq: int = 0

        self.global_revoked_after: int = 0
        self.user_revoked_after: dict[UUID, int] = {}
        self.brand_revoked_after: dict[UUID, int] = {}

        self.email_domains: dict[UUID, dict[str, Any]] = {}
        self.email_templates: dict[str, dict[str, Any]] = {}
        self.email_suppressions: dict[UUID, dict[str, Any]] = {}
        self.email_queue: dict[UUID, dict[str, Any]] = {}

        # Phase 3 collections
        self._budget_lock = threading.Lock()
        self.pricing_rules: dict[tuple[UUID, str, str], dict[str, Any]] = {}
        self.monthly_usage: dict[tuple[UUID, str], dict[str, Any]] = {}
        self.billing_periods: dict[UUID, dict[str, Any]] = {}
        self.billing_items: dict[UUID, dict[str, Any]] = {}
        self.lgpd_consents: dict[UUID, dict[str, Any]] = {}
        self.brand_integrations: dict[tuple[UUID, str], dict[str, Any]] = {}
        self.schedules: dict[UUID, dict[str, Any]] = {}
        self.render_jobs: dict[UUID, dict[str, Any]] = {}
        self.media_assets: dict[UUID, dict[str, Any]] = {}
        self.notifications: list[dict[str, Any]] = []
        self.external_api_cache: dict[str, dict[str, Any]] = {}
        self.health_heartbeats: dict[str, dict[str, Any]] = {}

        # Phase 4 collections
        self.style_sheets: dict[UUID, dict[str, Any]] = {}
        self.seasons: dict[UUID, dict[str, Any]] = {}
        self.episodes: dict[UUID, dict[str, Any]] = {}
        self.content_items: dict[UUID, dict[str, Any]] = {}
        self.agent_runs: list[dict[str, Any]] = []

    # -- Audit immutability guard ------------------------------------------------
    def update_audit_log(self, *_args: Any, **_kwargs: Any) -> None:
        raise PermissionError("audit_logs is append-only and immutable (UPDATE forbidden)")

    def delete_audit_log(self, *_args: Any, **_kwargs: Any) -> None:
        raise PermissionError("audit_logs is append-only and immutable (DELETE forbidden)")

    # -- Users & memberships -----------------------------------------------------
    def get_user_profile(self, user_id: UUID) -> dict[str, Any] | None:
        user = self.users.get(user_id)
        return copy.deepcopy(user) if user else None

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        target = email.strip().lower()
        for user in self.users.values():
            if user["email"].lower() == target:
                return copy.deepcopy(user)
        return None

    def upsert_user_profile(
        self,
        *,
        user_id: UUID,
        full_name: str,
        email: str,
        is_super_admin: bool = False,
        status: str = "ACTIVE",
    ) -> dict[str, Any]:
        now = utcnow()
        existing = self.users.get(user_id)
        if existing:
            existing["full_name"] = full_name
            existing["email"] = email.strip().lower()
            existing["is_super_admin"] = is_super_admin
            existing["status"] = status
            existing["updated_at"] = now
            return copy.deepcopy(existing)
        record: dict[str, Any] = {
            "id": user_id,
            "full_name": full_name,
            "email": email.strip().lower(),
            "is_super_admin": is_super_admin,
            "status": status,
            "mfa_enrolled_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.users[user_id] = record
        return copy.deepcopy(record)

    def list_super_admins(self) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(u)
            for u in self.users.values()
            if u.get("is_super_admin") is True
        ]

    def set_super_admin(self, user_id: UUID, is_super_admin: bool) -> dict[str, Any] | None:
        user = self.users.get(user_id)
        if not user:
            return None
        user["is_super_admin"] = is_super_admin
        user["updated_at"] = utcnow()
        return copy.deepcopy(user)

    def mark_mfa_enrolled(self, user_id: UUID) -> dict[str, Any] | None:
        user = self.users.get(user_id)
        if not user:
            return None
        now = utcnow()
        user["mfa_enrolled_at"] = now
        user["updated_at"] = now
        return copy.deepcopy(user)

    def list_user_memberships(self, user_id: UUID) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for (brand_id, uid), mem in self.memberships.items():
            if uid == user_id and mem["status"] == "ACTIVE":
                brand = self.brands.get(brand_id)
                if brand:
                    rows.append({**copy.deepcopy(mem), "brand": copy.deepcopy(brand)})
        return rows

    def upsert_brand_membership(
        self,
        *,
        brand_profile_id: UUID,
        user_id: UUID,
        role: str,
        invited_by: UUID | None = None,
    ) -> dict[str, Any]:
        now = utcnow()
        key = (brand_profile_id, user_id)
        existing = self.memberships.get(key)
        if existing:
            existing["role"] = role
            existing["status"] = "ACTIVE"
            existing["revoked_at"] = None
            existing["updated_at"] = now
            return copy.deepcopy(existing)
        record: dict[str, Any] = {
            "id": uuid4(),
            "brand_profile_id": brand_profile_id,
            "user_id": user_id,
            "role": role,
            "status": "ACTIVE",
            "invited_by": invited_by,
            "revoked_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.memberships[key] = record
        return copy.deepcopy(record)

    # -- Organizations & brands --------------------------------------------------
    def list_organizations(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(o) for o in self.organizations.values()]

    def get_organization(self, org_id: UUID) -> dict[str, Any] | None:
        org = self.organizations.get(org_id)
        return copy.deepcopy(org) if org else None

    def create_organization(self, data: dict[str, Any]) -> dict[str, Any]:
        cnpj = data.get("cnpj")
        if cnpj is not None:
            normalized_cnpj = str(cnpj).strip().upper()
            if not CNPJ_RE.match(normalized_cnpj):
                raise ValueError("invalid_cnpj")
            for existing in self.organizations.values():
                if existing.get("cnpj") == normalized_cnpj:
                    raise FileExistsError("duplicate_cnpj")
            data = {**data, "cnpj": normalized_cnpj}
        now = utcnow()
        org_id = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": org_id,
            "legal_name": data["legal_name"],
            "trade_name": data.get("trade_name"),
            "cnpj": data.get("cnpj"),
            "industry_segment": data.get("industry_segment"),
            "state_uf": data.get("state_uf"),
            "city_name": data.get("city_name"),
            "is_active": data.get("is_active", True),
            "created_at": now,
            "updated_at": now,
        }
        self.organizations[org_id] = record
        return copy.deepcopy(record)

    def update_organization(self, org_id: UUID, data: dict[str, Any]) -> dict[str, Any] | None:
        org = self.organizations.get(org_id)
        if not org:
            return None
        if "cnpj" in data and data["cnpj"] is not None:
            normalized = str(data["cnpj"]).strip().upper()
            if not CNPJ_RE.match(normalized):
                raise ValueError("invalid_cnpj")
            for oid, existing in self.organizations.items():
                if oid != org_id and existing.get("cnpj") == normalized:
                    raise FileExistsError("duplicate_cnpj")
            data = {**data, "cnpj": normalized}
        for key, value in data.items():
            if key != "id" and key in org:
                org[key] = value
        org["updated_at"] = utcnow()
        return copy.deepcopy(org)

    def list_brands(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(b) for b in self.brands.values()]

    def get_brand(self, brand_id: UUID) -> dict[str, Any] | None:
        brand = self.brands.get(brand_id)
        return copy.deepcopy(brand) if brand else None

    def create_brand(self, data: dict[str, Any]) -> dict[str, Any]:
        slug = data["slug"].strip().lower()
        for existing in self.brands.values():
            if existing["slug"] == slug:
                raise FileExistsError("duplicate_slug")
        now = utcnow()
        brand_id = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": brand_id,
            "organization_id": data["organization_id"],
            "slug": slug,
            "display_name": data["display_name"],
            "industry_segment": data.get("industry_segment"),
            "timezone": data.get("timezone", "America/Sao_Paulo"),
            "strict_four_eyes": data.get("strict_four_eyes", True),
            "status": data.get("status", "ACTIVE"),
            "daily_feed_post_limit": data.get("daily_feed_post_limit", 3),
            "min_feed_interval_hours": data.get("min_feed_interval_hours", 3),
            "monthly_render_cap": data.get("monthly_render_cap", 100),
            "monthly_revision_cap": data.get("monthly_revision_cap", 50),
            "offboarded_at": data.get("offboarded_at"),
            "offboarded_by": data.get("offboarded_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.brands[brand_id] = record
        return copy.deepcopy(record)

    def update_brand(self, brand_id: UUID, updates: dict[str, Any]) -> dict[str, Any] | None:
        brand = self.brands.get(brand_id)
        if not brand:
            return None
        for key, value in updates.items():
            if key != "id" and key in brand:
                brand[key] = value
        brand["updated_at"] = utcnow()
        return copy.deepcopy(brand)

    # -- Pricing rules, atomic Budget Cap & billing ------------------------------
    def list_pricing_rules(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(r)
            for (bid, _fmt, _eff), r in self.pricing_rules.items()
            if bid == brand_profile_id
        ]
        rows.sort(key=lambda r: (r["format"], r["effective_from"]), reverse=True)
        return rows

    def upsert_pricing_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        bid = data["brand_profile_id"]
        fmt = str(data["format"])
        eff = str(data["effective_from"])
        key = (bid, fmt, eff)
        now = utcnow()
        existing = self.pricing_rules.get(key)
        if existing:
            existing["unit_price_cents"] = int(data["unit_price_cents"])
            existing["updated_at"] = now
            return copy.deepcopy(existing)
        record: dict[str, Any] = {
            "id": uuid4(),
            "brand_profile_id": bid,
            "format": fmt,
            "unit_price_cents": int(data["unit_price_cents"]),
            "effective_from": eff,
            "created_by": data.get("created_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.pricing_rules[key] = record
        return copy.deepcopy(record)

    def get_monthly_usage(
        self, brand_profile_id: UUID, usage_month: str
    ) -> dict[str, Any]:
        existing = self.monthly_usage.get((brand_profile_id, usage_month))
        if existing:
            return copy.deepcopy(existing)
        return {
            "brand_profile_id": brand_profile_id,
            "usage_month": usage_month,
            "paid_renders_count": 0,
            "revisions_count": 0,
            "alerted_80_at": None,
            "alerted_100_at": None,
        }

    def consume_budget_cap_atomic(
        self,
        *,
        brand_profile_id: UUID,
        kind: str,
        event_utc: datetime,
    ) -> dict[str, Any]:
        """Thread-locked equivalent of PostgreSQL SELECT ... FOR UPDATE."""
        with self._budget_lock:
            brand = self.brands.get(brand_profile_id)
            if not brand:
                raise KeyError("brand_not_found")
            tz_name = str(brand.get("timezone", "America/Sao_Paulo"))
            usage_month = brand_local_month_iso(event_utc, tz_name)
            key = (brand_profile_id, usage_month)
            usage = self.monthly_usage.setdefault(
                key,
                {
                    "brand_profile_id": brand_profile_id,
                    "usage_month": usage_month,
                    "paid_renders_count": 0,
                    "revisions_count": 0,
                    "alerted_80_at": None,
                    "alerted_100_at": None,
                },
            )
            if kind == "PAID_RENDER":
                limit = int(brand.get("monthly_render_cap", 0))
                current = int(usage["paid_renders_count"])
                next_count = current + 1
            elif kind == "REVISION":
                limit = int(brand.get("monthly_revision_cap", 0))
                current = int(usage["revisions_count"])
                next_count = current + 1
            else:
                raise ValueError("invalid_budget_kind")

            if limit == 0 or next_count > limit:
                return {
                    "allowed": False,
                    "usage_month": usage_month,
                    "current_count": current,
                    "cap_limit": limit,
                    "usage_pct": 100.0,
                    "threshold_crossed": "100%",
                }

            pct = round((next_count / limit) * 100.0, 2)
            threshold = "NONE"
            now = utcnow()
            if pct >= 100.0:
                threshold = "100%"
                if usage["alerted_100_at"] is None:
                    usage["alerted_100_at"] = now
            elif pct >= 80.0 and usage["alerted_80_at"] is None:
                threshold = "80%"
                usage["alerted_80_at"] = now

            if kind == "PAID_RENDER":
                usage["paid_renders_count"] = next_count
            else:
                usage["revisions_count"] = next_count

            return {
                "allowed": True,
                "usage_month": usage_month,
                "current_count": next_count,
                "cap_limit": limit,
                "usage_pct": pct,
                "threshold_crossed": threshold,
            }

    def _recompute_billing_period_totals(self, period_id: UUID) -> None:
        period = self.billing_periods.get(period_id)
        if not period:
            return
        items = [it for it in self.billing_items.values() if it["billing_period_id"] == period_id]
        period["total_client_price_cents"] = sum(int(it["unit_price_cents"]) for it in items)
        period["total_internal_cost_cents"] = sum(int(it["internal_cost_cents"]) for it in items)
        period["total_token_cost_cents"] = sum(int(it["token_cost_cents"]) for it in items)
        period["total_margin_cents"] = sum(int(it["margin_cents"]) for it in items)
        period["updated_at"] = utcnow()

    def create_billing_period(self, data: dict[str, Any]) -> dict[str, Any]:
        bid = data["brand_profile_id"]
        bmonth = str(data["billing_month"])
        existing = self.get_billing_period_by_month(bid, bmonth)
        if existing is not None:
            return existing
        now = utcnow()
        period_id = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": period_id,
            "brand_profile_id": bid,
            "billing_month": bmonth,
            "status": data.get("status", "ESTIMATED"),
            "closed_at": data.get("closed_at"),
            "closed_by": data.get("closed_by"),
            "total_client_price_cents": int(data.get("total_client_price_cents", 0)),
            "total_internal_cost_cents": int(data.get("total_internal_cost_cents", 0)),
            "total_token_cost_cents": int(data.get("total_token_cost_cents", 0)),
            "total_margin_cents": int(data.get("total_margin_cents", 0)),
            "created_at": now,
            "updated_at": now,
        }
        self.billing_periods[period_id] = record
        return copy.deepcopy(record)

    def get_billing_period(self, period_id: UUID) -> dict[str, Any] | None:
        period = self.billing_periods.get(period_id)
        return copy.deepcopy(period) if period else None

    def get_billing_period_by_month(
        self, brand_profile_id: UUID, billing_month: str
    ) -> dict[str, Any] | None:
        target = str(billing_month)
        for p in self.billing_periods.values():
            if p["brand_profile_id"] == brand_profile_id and str(p["billing_month"]) == target:
                return copy.deepcopy(p)
        return None

    def list_billing_periods(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(p)
            for p in self.billing_periods.values()
            if p["brand_profile_id"] == brand_profile_id
        ]
        rows.sort(key=lambda r: str(r["billing_month"]), reverse=True)
        return rows

    def upsert_billing_item(self, data: dict[str, Any]) -> dict[str, Any]:
        period_id = data["billing_period_id"]
        period = self.billing_periods.get(period_id)
        if not period:
            raise ValueError("billing_period_not_found")
        if period["status"] == "CONSOLIDATED":
            raise PermissionError("consolidated_period_immutable")

        bid = data["brand_profile_id"]
        bmonth = str(data["billing_month"])
        cid = data["content_item_id"]
        unit_price = int(data["unit_price_cents"])
        internal_cost = int(data.get("internal_cost_cents", 0))
        token_cost = int(data.get("token_cost_cents", 0))
        margin = unit_price - internal_cost - token_cost

        for existing in self.billing_items.values():
            if (
                existing["brand_profile_id"] == bid
                and str(existing["billing_month"]) == bmonth
                and existing["content_item_id"] == cid
            ):
                existing["series_id"] = data.get("series_id")
                existing["item_title"] = data["item_title"]
                existing["item_format"] = data["item_format"]
                existing["unit_price_cents"] = unit_price
                existing["internal_cost_cents"] = internal_cost
                existing["token_cost_cents"] = token_cost
                existing["margin_cents"] = margin
                existing["frozen_snapshot"] = copy.deepcopy(data.get("frozen_snapshot", {}))
                self._recompute_billing_period_totals(period_id)
                return copy.deepcopy(existing)

        item_id = uuid4()
        record: dict[str, Any] = {
            "id": item_id,
            "billing_period_id": period_id,
            "brand_profile_id": bid,
            "billing_month": bmonth,
            "content_item_id": cid,
            "series_id": data.get("series_id"),
            "item_title": data["item_title"],
            "item_format": data["item_format"],
            "unit_price_cents": unit_price,
            "internal_cost_cents": internal_cost,
            "token_cost_cents": token_cost,
            "margin_cents": margin,
            "frozen_snapshot": copy.deepcopy(data.get("frozen_snapshot", {})),
            "created_at": utcnow(),
        }
        self.billing_items[item_id] = record
        self._recompute_billing_period_totals(period_id)
        return copy.deepcopy(record)

    def list_billing_items(
        self, brand_profile_id: UUID, billing_month: str
    ) -> list[dict[str, Any]]:
        target = str(billing_month)
        rows = [
            copy.deepcopy(it)
            for it in self.billing_items.values()
            if it["brand_profile_id"] == brand_profile_id and str(it["billing_month"]) == target
        ]
        rows.sort(key=lambda r: (str(r.get("series_id") or "zzz"), r["created_at"]))
        return rows

    def consolidate_billing_period(
        self, period_id: UUID, closed_by: UUID
    ) -> dict[str, Any] | None:
        period = self.billing_periods.get(period_id)
        if not period:
            return None
        if period["status"] == "CONSOLIDATED":
            raise PermissionError("consolidated_period_immutable")
        self._recompute_billing_period_totals(period_id)
        now = utcnow()
        period["status"] = "CONSOLIDATED"
        period["closed_at"] = now
        period["closed_by"] = closed_by
        period["updated_at"] = now
        return copy.deepcopy(period)

    def get_client_portal_billing_periods(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": p["id"],
                "brand_profile_id": p["brand_profile_id"],
                "billing_month": p["billing_month"],
                "status": p["status"],
                "closed_at": p.get("closed_at"),
                "total_client_price_cents": int(p.get("total_client_price_cents", 0)),
            }
            for p in self.list_billing_periods(brand_profile_id)
        ]

    def get_client_portal_billing_items(
        self, brand_profile_id: UUID, billing_month: str
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": it["id"],
                "billing_period_id": it["billing_period_id"],
                "brand_profile_id": it["brand_profile_id"],
                "billing_month": it["billing_month"],
                "content_item_id": it["content_item_id"],
                "series_id": it.get("series_id"),
                "item_title": it["item_title"],
                "item_format": it["item_format"],
                "unit_price_cents": int(it["unit_price_cents"]),
                "created_at": it["created_at"],
            }
            for it in self.list_billing_items(brand_profile_id, billing_month)
        ]

    def get_client_portal_content_items(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": c["id"],
                "brand_profile_id": c["brand_profile_id"],
                "season_id": c.get("season_id"),
                "episode_id": c.get("episode_id"),
                "format": c["format"],
                "title": c["title"],
                "caption_body": c.get("caption_body", ""),
                "status": c["status"],
                "version": int(c["version"]),
                "editorial_approved_at": c.get("editorial_approved_at"),
                "final_approved_at": c.get("final_approved_at"),
                "published_at": c.get("published_at"),
                "updated_at": c["updated_at"],
            }
            for c in self.list_content_items(brand_profile_id)
            if not bool(c.get("is_archived", False))
        ]

    def get_client_portal_notifications(
        self, brand_profile_id: UUID
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": n["id"],
                "brand_profile_id": n["brand_profile_id"],
                "category": n["category"],
                "title": n["title"],
                "body": n["body"],
                "quick_action_url": n.get("quick_action_url"),
                "read_at": n.get("read_at"),
                "created_at": n["created_at"],
            }
            for n in self.list_notifications(brand_profile_id, client_only=True)
        ]

    # -- LGPD consents & anonymization -------------------------------------------
    def list_lgpd_consents(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(c)
            for c in self.lgpd_consents.values()
            if c["brand_profile_id"] == brand_profile_id
        ]
        rows.sort(key=lambda r: r["accepted_at"], reverse=True)
        return rows

    def create_lgpd_consent(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utcnow()
        cid = uuid4()
        record: dict[str, Any] = {
            "id": cid,
            "brand_profile_id": data["brand_profile_id"],
            "consent_type": data["consent_type"],
            "responsible_name": data["responsible_name"],
            "responsible_user_id": data.get("responsible_user_id"),
            "terms_version": data["terms_version"],
            "ip_address": data.get("ip_address", "127.0.0.1"),
            "accepted_at": now,
            "revoked_at": None,
            "created_at": now,
        }
        self.lgpd_consents[cid] = record
        return copy.deepcopy(record)

    def anonymize_user_pii(self, user_id: UUID, brand_profile_id: UUID) -> dict[str, Any] | None:
        """Anonymizes editable PII only; preserves audit_logs & closed billing."""
        user = self.users.get(user_id)
        if not user:
            return None
        now = utcnow()
        user["full_name"] = "Usuário Anonimizado"
        user["email"] = f"anon-{str(user_id)[:8]}@anonymized.invalid"
        user["status"] = "ANONYMIZED"
        user["anonymized_at"] = now
        user["updated_at"] = now
        mem = self.memberships.get((brand_profile_id, user_id))
        if mem:
            mem["status"] = "REVOKED"
            mem["revoked_at"] = now
        return copy.deepcopy(user)

    # -- Brand integrations (vault refs only) ------------------------------------
    def list_brand_integrations(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(i)
            for (bid, _prov), i in self.brand_integrations.items()
            if bid == brand_profile_id
        ]

    def get_brand_integration(
        self, brand_profile_id: UUID, provider: str
    ) -> dict[str, Any] | None:
        item = self.brand_integrations.get((brand_profile_id, provider))
        return copy.deepcopy(item) if item else None

    def upsert_brand_integration(self, data: dict[str, Any]) -> dict[str, Any]:
        bid = data["brand_profile_id"]
        provider = str(data["provider"])
        key = (bid, provider)
        now = utcnow()
        existing = self.brand_integrations.get(key)
        if existing:
            existing["access_mode"] = data["access_mode"]
            existing["scoped_folder_id"] = data.get("scoped_folder_id")
            if "vault_secret_ref" in data:
                existing["vault_secret_ref"] = data["vault_secret_ref"]
            existing["token_expires_at"] = data.get("token_expires_at")
            existing["status"] = "ACTIVE"
            existing["revoked_at"] = None
            existing["updated_at"] = now
            return copy.deepcopy(existing)
        record: dict[str, Any] = {
            "id": uuid4(),
            "brand_profile_id": bid,
            "provider": provider,
            "vault_secret_ref": data.get("vault_secret_ref"),
            "access_mode": data["access_mode"],
            "scoped_folder_id": data.get("scoped_folder_id"),
            "token_expires_at": data.get("token_expires_at"),
            "status": "ACTIVE",
            "revoked_at": None,
            "created_by": data.get("created_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.brand_integrations[key] = record
        return copy.deepcopy(record)

    def revoke_brand_integration(
        self, brand_profile_id: UUID, provider: str
    ) -> dict[str, Any] | None:
        item = self.brand_integrations.get((brand_profile_id, provider))
        if not item:
            return None
        item["status"] = "REVOKED"
        item["vault_secret_ref"] = None
        item["revoked_at"] = utcnow()
        item["updated_at"] = utcnow()
        return copy.deepcopy(item)

    def revoke_all_brand_integrations(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        revoked: list[dict[str, Any]] = []
        now = utcnow()
        for (bid, _prov), item in self.brand_integrations.items():
            if bid == brand_profile_id and item["status"] != "REVOKED":
                item["status"] = "REVOKED"
                item["revoked_at"] = now
                item["updated_at"] = now
                revoked.append(copy.deepcopy(item))
        return revoked

    # -- Schedules & render jobs (for clean offboarding cascade & Calendar) ------
    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        content_item_id = data.get("content_item_id")
        if content_item_id is not None and content_item_id in self.content_items:
            item = self.content_items[content_item_id]
            if data.get("status", "SCHEDULED") == "SCHEDULED":
                if (
                    not item.get("editorial_approved_by")
                    or not item.get("final_approved_by")
                    or not item.get("snapshot_hash")
                ):
                    raise ValueError("scheduling_requires_double_approval")
                if data.get("snapshot_hash") and data["snapshot_hash"] != item.get("snapshot_hash"):
                    raise ValueError("schedule_snapshot_mismatch")
        now = utcnow()
        sid = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": sid,
            "brand_profile_id": data["brand_profile_id"],
            "content_item_id": content_item_id,
            "status": data.get("status", "SCHEDULED"),
            "scheduled_at_utc": data.get("scheduled_at_utc", now + timedelta(days=1)),
            "idempotency_key": data.get("idempotency_key") or f"sched_{sid}",
            "snapshot_hash": data.get("snapshot_hash"),
            "first_failed_at": data.get("first_failed_at"),
            "last_error_code": data.get("last_error_code"),
            "fallback_zip_asset_id": data.get("fallback_zip_asset_id"),
            "published_external_id": data.get("published_external_id"),
            "created_by": data.get("created_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.schedules[sid] = record
        return copy.deepcopy(record)

    def get_schedule(self, schedule_id: UUID) -> dict[str, Any] | None:
        sched = self.schedules.get(schedule_id)
        return copy.deepcopy(sched) if sched else None

    def update_schedule(
        self, schedule_id: UUID, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        sched = self.schedules.get(schedule_id)
        if not sched:
            return None
        for key, value in updates.items():
            if key in sched and key not in ("id", "brand_profile_id", "created_at"):
                sched[key] = copy.deepcopy(value)
        sched["updated_at"] = utcnow()
        return copy.deepcopy(sched)

    def list_schedules(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(s)
            for s in self.schedules.values()
            if s["brand_profile_id"] == brand_profile_id
        ]
        rows.sort(key=lambda r: r["scheduled_at_utc"])
        return rows

    def cancel_future_schedules(self, brand_profile_id: UUID) -> int:
        count = 0
        for s in self.schedules.values():
            if (
                s["brand_profile_id"] == brand_profile_id
                and s["status"] in ("SCHEDULED", "PUBLISHING", "PAUSED_ON_EDIT")
            ):
                s["status"] = "CANCELLED"
                s["updated_at"] = utcnow()
                count += 1
        return count

    def create_render_job(self, data: dict[str, Any]) -> dict[str, Any]:
        jid = data.get("id") or uuid4()
        record = {
            "id": jid,
            "brand_profile_id": data["brand_profile_id"],
            "content_item_id": data.get("content_item_id"),
            "job_tier": data.get("job_tier", "ECONOMY_540X960"),
            "snapshot_hash": data.get("snapshot_hash"),
            "content_version": int(data.get("content_version", 1)),
            "status": data.get("status", "QUEUED"),
            "cancel_reason": None,
            "cancelled_at": None,
            "requested_by": data.get("requested_by"),
            "created_at": utcnow(),
            "updated_at": utcnow(),
        }
        self.render_jobs[jid] = record
        return copy.deepcopy(record)

    def get_render_job(self, job_id: UUID) -> dict[str, Any] | None:
        job = self.render_jobs.get(job_id)
        return copy.deepcopy(job) if job else None

    def cancel_render_job(self, job_id: UUID, reason: str) -> dict[str, Any] | None:
        job = self.render_jobs.get(job_id)
        if not job:
            return None
        if job["status"] in ("QUEUED", "RUNNING"):
            now = utcnow()
            job["status"] = "CANCELLED"
            job["cancel_reason"] = reason
            job["cancelled_at"] = now
            job["updated_at"] = now
        return copy.deepcopy(job)

    def list_render_jobs(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(j)
            for j in self.render_jobs.values()
            if j["brand_profile_id"] == brand_profile_id
        ]

    def cancel_active_render_jobs(self, brand_profile_id: UUID, reason: str) -> int:
        count = 0
        for j in self.render_jobs.values():
            if (
                j["brand_profile_id"] == brand_profile_id
                and j["status"] in ("QUEUED", "RUNNING")
            ):
                j["status"] = "CANCELLED"
                j["cancel_reason"] = reason
                count += 1
        return count

    def create_media_asset(self, data: dict[str, Any]) -> dict[str, Any]:
        aid = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": aid,
            "brand_profile_id": data["brand_profile_id"],
            "content_item_id": data.get("content_item_id"),
            "r2_key": data["r2_key"],
            "retention_class": data.get("retention_class", "FINAL_PACKAGE_24M"),
            "expires_at": data.get("expires_at"),
            "detected_mime": data.get("detected_mime", "application/zip"),
            "file_size_bytes": int(data.get("file_size_bytes", 1)),
            "duration_seconds": data.get("duration_seconds"),
            "codec": data.get("codec"),
            "width": data.get("width"),
            "height": data.get("height"),
            "sha256_checksum": data["sha256_checksum"],
            "public_manifest": copy.deepcopy(data.get("public_manifest", {})),
            "created_by": data.get("created_by"),
            "created_at": utcnow(),
        }
        self.media_assets[aid] = record
        return copy.deepcopy(record)

    def get_media_asset(self, asset_id: UUID) -> dict[str, Any] | None:
        asset = self.media_assets.get(asset_id)
        return copy.deepcopy(asset) if asset else None

    def list_media_assets(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(a)
            for a in self.media_assets.values()
            if a["brand_profile_id"] == brand_profile_id
        ]

    # -- Notifications -----------------------------------------------------------
    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]:
        record: dict[str, Any] = {
            "id": uuid4(),
            "brand_profile_id": data["brand_profile_id"],
            "category": data.get("category", "SYSTEM"),
            "title": data["title"],
            "body": data.get("body", ""),
            "quick_action_url": data.get("quick_action_url"),
            # Governance rule: client_visible MUST default to False
            "client_visible": bool(data.get("client_visible", False)),
            "read_at": None,
            "created_at": utcnow(),
        }
        self.notifications.append(record)
        return copy.deepcopy(record)

    def list_notifications(
        self, brand_profile_id: UUID, *, client_only: bool = False
    ) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(n)
            for n in self.notifications
            if n["brand_profile_id"] == brand_profile_id
            and (not client_only or n["client_visible"] is True)
        ]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows

    def mark_notification_read(
        self, notification_id: UUID, brand_profile_id: UUID
    ) -> dict[str, Any] | None:
        for n in self.notifications:
            if n["id"] == notification_id and n["brand_profile_id"] == brand_profile_id:
                if n.get("read_at") is None:
                    n["read_at"] = utcnow()
                return copy.deepcopy(n)
        return None

    # -- External API cache & health heartbeats ----------------------------------
    def get_api_cache(self, cache_key: str) -> dict[str, Any] | None:
        entry = self.external_api_cache.get(cache_key)
        if not entry:
            return None
        if entry["expires_at"] <= utcnow():
            self.external_api_cache.pop(cache_key, None)
            return None
        return copy.deepcopy(entry)

    def set_api_cache(
        self,
        *,
        cache_key: str,
        provider: str,
        payload: Any,
        ttl_seconds: int,
    ) -> dict[str, Any]:
        now = utcnow()
        entry: dict[str, Any] = {
            "cache_key": cache_key,
            "provider": provider,
            "payload": copy.deepcopy(payload),
            "fetched_at": now,
            "expires_at": now + timedelta(seconds=max(1, ttl_seconds)),
        }
        self.external_api_cache[cache_key] = entry
        return copy.deepcopy(entry)

    def record_provider_success(self, service_name: str) -> dict[str, Any]:
        now = utcnow()
        entry: dict[str, Any] = {
            "service_name": service_name,
            "last_heartbeat_at": now,
            "consecutive_failures": 0,
            "last_error": None,
            "updated_at": now,
        }
        self.health_heartbeats[service_name] = entry
        return copy.deepcopy(entry)

    def record_provider_failure(self, service_name: str, error_msg: str) -> dict[str, Any]:
        now = utcnow()
        prev = self.health_heartbeats.get(service_name)
        count = int(prev["consecutive_failures"]) + 1 if prev else 1
        entry: dict[str, Any] = {
            "service_name": service_name,
            "last_heartbeat_at": now,
            "consecutive_failures": count,
            "last_error": error_msg[:300],
            "updated_at": now,
        }
        self.health_heartbeats[service_name] = entry
        return copy.deepcopy(entry)

    def get_heartbeat(self, service_name: str) -> dict[str, Any] | None:
        entry = self.health_heartbeats.get(service_name)
        return copy.deepcopy(entry) if entry else None

    def list_heartbeats(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(h) for h in self.health_heartbeats.values()]

    # -- Phase 4: Style sheets, seasons, episodes, content items & agent runs ----
    def list_style_sheets(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(s)
            for s in self.style_sheets.values()
            if s["brand_profile_id"] == brand_profile_id
        ]
        rows.sort(key=lambda r: r["updated_at"], reverse=True)
        return rows

    def get_style_sheet(self, sheet_id: UUID) -> dict[str, Any] | None:
        s = self.style_sheets.get(sheet_id)
        return copy.deepcopy(s) if s else None

    def create_style_sheet(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utcnow()
        sid = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": sid,
            "brand_profile_id": data["brand_profile_id"],
            "name": data["name"],
            "version": 1,
            "style_sheet_json": copy.deepcopy(data["style_sheet_json"]),
            "style_sheet_hash": data["style_sheet_hash"],
            "reference_media_keys": list(data.get("reference_media_keys", [])),
            "is_active": bool(data.get("is_active", True)),
            "created_by": data.get("created_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.style_sheets[sid] = record
        return copy.deepcopy(record)

    def update_style_sheet(
        self, sheet_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        record = self.style_sheets.get(sheet_id)
        if not record:
            return None
        if int(record["version"]) != expected_version:
            raise OptimisticConflictError("style_sheet_version_conflict")
        for key, value in updates.items():
            if key in record and key not in ("id", "brand_profile_id", "version"):
                record[key] = copy.deepcopy(value)
        record["version"] = int(record["version"]) + 1
        record["updated_at"] = utcnow()
        return copy.deepcopy(record)

    def list_seasons(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(s)
            for s in self.seasons.values()
            if s["brand_profile_id"] == brand_profile_id
        ]
        rows.sort(key=lambda r: (r["season_number"], r["title"]))
        return rows

    def get_season(self, season_id: UUID) -> dict[str, Any] | None:
        s = self.seasons.get(season_id)
        return copy.deepcopy(s) if s else None

    def create_season(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utcnow()
        sid = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": sid,
            "brand_profile_id": data["brand_profile_id"],
            "title": data["title"],
            "season_number": int(data.get("season_number", 1)),
            "bible_markdown": data.get("bible_markdown", ""),
            "anchored_visual_refs": copy.deepcopy(data.get("anchored_visual_refs", [])),
            "status": data.get("status", "ACTIVE"),
            "version": 1,
            "created_by": data.get("created_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.seasons[sid] = record
        return copy.deepcopy(record)

    def update_season(
        self, season_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        record = self.seasons.get(season_id)
        if not record:
            return None
        if int(record["version"]) != expected_version:
            raise OptimisticConflictError("season_version_conflict")
        for key, value in updates.items():
            if key in record and key not in ("id", "brand_profile_id", "version"):
                record[key] = copy.deepcopy(value)
        record["version"] = int(record["version"]) + 1
        record["updated_at"] = utcnow()
        return copy.deepcopy(record)

    def list_episodes(self, season_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(e) for e in self.episodes.values() if e["season_id"] == season_id
        ]
        rows.sort(key=lambda r: (r["chained_publish_order"], r["episode_number"]))
        return rows

    def get_episode(self, episode_id: UUID) -> dict[str, Any] | None:
        e = self.episodes.get(episode_id)
        return copy.deepcopy(e) if e else None

    def create_episode(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utcnow()
        eid = data.get("id") or uuid4()
        ep_num = int(data["episode_number"])
        record: dict[str, Any] = {
            "id": eid,
            "brand_profile_id": data["brand_profile_id"],
            "season_id": data["season_id"],
            "episode_number": ep_num,
            "title": data["title"],
            "recap_text": data.get("recap_text", ""),
            "cliffhanger_text": data.get("cliffhanger_text", ""),
            "next_episode_alert_active": False,
            "next_episode_alert_reason": None,
            "chained_publish_order": int(data.get("chained_publish_order", ep_num)),
            "version": 1,
            "created_at": now,
            "updated_at": now,
        }
        self.episodes[eid] = record
        return copy.deepcopy(record)

    def update_episode(
        self, episode_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        record = self.episodes.get(episode_id)
        if not record:
            return None
        if int(record["version"]) != expected_version:
            raise OptimisticConflictError("episode_version_conflict")
        for key, value in updates.items():
            if key in record and key not in ("id", "brand_profile_id", "season_id", "version"):
                record[key] = value
        record["version"] = int(record["version"]) + 1
        record["updated_at"] = utcnow()
        return copy.deepcopy(record)

    def list_content_items(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(c)
            for c in self.content_items.values()
            if c["brand_profile_id"] == brand_profile_id and not c.get("is_archived", False)
        ]
        rows.sort(key=lambda r: r["updated_at"], reverse=True)
        return rows

    def get_content_item(self, item_id: UUID) -> dict[str, Any] | None:
        c = self.content_items.get(item_id)
        return copy.deepcopy(c) if c else None

    def create_content_item(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utcnow()
        cid = data.get("id") or uuid4()
        record: dict[str, Any] = {
            "id": cid,
            "brand_profile_id": data["brand_profile_id"],
            "season_id": data.get("season_id"),
            "episode_id": data.get("episode_id"),
            "format": data["format"],
            "title": data["title"],
            "script_body": data.get("script_body", ""),
            "caption_body": data.get("caption_body", ""),
            "crop_safe_zone_config": copy.deepcopy(data.get("crop_safe_zone_config", {})),
            "style_sheet_id": data.get("style_sheet_id"),
            "style_sheet_hash": data.get("style_sheet_hash"),
            "status": "DRAFT",
            "version": 1,
            "snapshot_hash": None,
            "editorial_approved_by": None,
            "editorial_approved_at": None,
            "final_approved_by": None,
            "final_approved_at": None,
            "published_at": None,
            "requires_voice_or_image_consent": bool(
                data.get("requires_voice_or_image_consent", False)
            ),
            "is_archived": False,
            "created_by": data.get("created_by"),
            "created_at": now,
            "updated_at": now,
        }
        self.content_items[cid] = record
        return copy.deepcopy(record)

    def _cascade_content_invalidation(self, item_id: UUID) -> None:
        now = utcnow()
        for sched in self.schedules.values():
            if sched.get("content_item_id") == item_id and sched["status"] in (
                "SCHEDULED",
                "PUBLISHING",
            ):
                sched["status"] = "PAUSED_ON_EDIT"
        for job in self.render_jobs.values():
            if job.get("content_item_id") == item_id and job["status"] in (
                "QUEUED",
                "RUNNING",
            ):
                job["status"] = "CANCELLED"
                job["cancel_reason"] = "CONTENT_EDITED_OR_ARCHIVED"
                job["updated_at"] = now

    def update_content_item(
        self, item_id: UUID, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        record = self.content_items.get(item_id)
        if not record:
            return None
        if int(record["version"]) != expected_version:
            raise OptimisticConflictError("content_item_version_conflict")

        editorial_fields = (
            "title",
            "script_body",
            "caption_body",
            "format",
            "crop_safe_zone_config",
            "style_sheet_id",
            "style_sheet_hash",
        )
        old_snapshot = record.get("snapshot_hash")
        old_status = record.get("status")
        old_archived = bool(record.get("is_archived", False))

        editorial_changed = any(
            field in updates and updates[field] != record.get(field) for field in editorial_fields
        )
        for key, value in updates.items():
            if key in record and key not in ("id", "brand_profile_id", "version"):
                record[key] = copy.deepcopy(value)

        if editorial_changed and (
            old_snapshot is not None
            or old_status in ("PENDING_EDITORIAL", "PENDING_FINAL", "PUBLISHED")
        ):
            record["snapshot_hash"] = None
            record["editorial_approved_by"] = None
            record["editorial_approved_at"] = None
            record["final_approved_by"] = None
            record["final_approved_at"] = None
            record["status"] = "DRAFT"
            self._cascade_content_invalidation(item_id)
        elif not old_archived and bool(record.get("is_archived", False)):
            self._cascade_content_invalidation(item_id)

        record["version"] = int(record["version"]) + 1
        record["updated_at"] = utcnow()
        return copy.deepcopy(record)

    def list_render_jobs_for_item(self, content_item_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(j)
            for j in self.render_jobs.values()
            if j.get("content_item_id") == content_item_id
        ]
        rows.sort(key=lambda r: r.get("created_at", utcnow()), reverse=True)
        return rows

    def create_agent_run(self, data: dict[str, Any]) -> dict[str, Any]:
        record: dict[str, Any] = {
            "id": uuid4(),
            "brand_profile_id": data["brand_profile_id"],
            "content_item_id": data["content_item_id"],
            "agent_code": data["agent_code"],
            "prompt_text": data.get("prompt_text", ""),
            "output_payload": copy.deepcopy(data.get("output_payload", {})),
            "qa_passed": data.get("qa_passed"),
            "token_input_count": int(data.get("token_input_count", 0)),
            "token_output_count": int(data.get("token_output_count", 0)),
            "internal_cost_cents": int(data.get("internal_cost_cents", 0)),
            "technical_logs": data.get("technical_logs"),
            "executed_by": data.get("executed_by"),
            "created_at": utcnow(),
        }
        self.agent_runs.append(record)
        return copy.deepcopy(record)

    def list_agent_runs(self, content_item_id: UUID) -> list[dict[str, Any]]:
        rows = [
            copy.deepcopy(r)
            for r in self.agent_runs
            if r["content_item_id"] == content_item_id
        ]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return rows

    # -- Invites -----------------------------------------------------------------
    def create_invite(self, data: dict[str, Any]) -> dict[str, Any]:
        token_hash = str(data["token_hash"])
        if not SHA256_RE.match(token_hash):
            raise ValueError("token_hash must be 64-char lowercase hex SHA-256")
        invite_id = uuid4()
        record: dict[str, Any] = {
            "id": invite_id,
            "token_hash": token_hash,
            "email": data["email"].strip().lower(),
            "purpose": data["purpose"],
            "brand_profile_id": data.get("brand_profile_id"),
            "target_role": data.get("target_role"),
            "target_super_admin": bool(data.get("target_super_admin", False)),
            "expires_at": data["expires_at"],
            "used_at": None,
            "revoked_at": None,
            "created_by": data.get("created_by"),
            "created_at": utcnow(),
        }
        self.invites[invite_id] = record
        return copy.deepcopy(record)

    def get_invite(self, invite_id: UUID) -> dict[str, Any] | None:
        inv = self.invites.get(invite_id)
        return copy.deepcopy(inv) if inv else None

    def get_invite_by_hash(self, token_hash: str) -> dict[str, Any] | None:
        for inv in self.invites.values():
            if inv["token_hash"] == token_hash:
                return copy.deepcopy(inv)
        return None

    def list_invites(self, *, brand_profile_id: UUID | None = None) -> list[dict[str, Any]]:
        rows = list(self.invites.values())
        if brand_profile_id is not None:
            rows = [r for r in rows if r.get("brand_profile_id") == brand_profile_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return [copy.deepcopy(r) for r in rows]

    def mark_invite_used(self, invite_id: UUID) -> dict[str, Any] | None:
        inv = self.invites.get(invite_id)
        if not inv:
            return None
        inv["used_at"] = utcnow()
        return copy.deepcopy(inv)

    def revoke_invite(self, invite_id: UUID) -> dict[str, Any] | None:
        inv = self.invites.get(invite_id)
        if not inv:
            return None
        inv["revoked_at"] = utcnow()
        return copy.deepcopy(inv)

    # -- Audit logs --------------------------------------------------------------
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
        self._audit_seq += 1
        entry: dict[str, Any] = {
            "id": self._audit_seq,
            "created_at": utcnow(),
            "actor_user_id": actor_user_id,
            "actor_role": actor_role,
            "brand_profile_id": brand_profile_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "http_status": http_status,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "metadata": sanitize_metadata(metadata or {}),
        }
        self._audit_logs.append(entry)
        return copy.deepcopy(entry)

    def list_audit_logs(self, *, limit: int = 100) -> list[dict[str, Any]]:
        return [copy.deepcopy(e) for e in reversed(self._audit_logs[-limit:])]

    # -- Kill switch -------------------------------------------------------------
    def revoke_sessions(
        self,
        *,
        scope: str,
        revoked_after_ts: int,
        user_id: UUID | None = None,
        brand_profile_id: UUID | None = None,
    ) -> None:
        if scope == "GLOBAL":
            self.global_revoked_after = max(self.global_revoked_after, revoked_after_ts)
        elif scope == "USER" and user_id is not None:
            prev = self.user_revoked_after.get(user_id, 0)
            self.user_revoked_after[user_id] = max(prev, revoked_after_ts)
        elif scope == "BRAND" and brand_profile_id is not None:
            prev = self.brand_revoked_after.get(brand_profile_id, 0)
            self.brand_revoked_after[brand_profile_id] = max(prev, revoked_after_ts)
        else:
            raise ValueError("invalid_kill_switch_scope")

    def is_session_revoked(
        self,
        *,
        user_id: UUID,
        brand_profile_ids: list[UUID],
        token_iat: int,
    ) -> bool:
        if self.global_revoked_after and token_iat <= self.global_revoked_after:
            return True
        user_cutoff = self.user_revoked_after.get(user_id, 0)
        if user_cutoff and token_iat <= user_cutoff:
            return True
        for bid in brand_profile_ids:
            brand_cutoff = self.brand_revoked_after.get(bid, 0)
            if brand_cutoff and token_iat <= brand_cutoff:
                return True
        return False

    # -- Email Hub ---------------------------------------------------------------
    def list_email_domains(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(d) for d in self.email_domains.values()]

    def create_email_domain(self, data: dict[str, Any]) -> dict[str, Any]:
        name = data["domain_name"].strip().lower()
        for existing in self.email_domains.values():
            if existing["domain_name"] == name:
                raise FileExistsError("duplicate_domain")
        now = utcnow()
        dom_id = uuid4()
        record: dict[str, Any] = {
            "id": dom_id,
            "domain_name": name,
            "transport_driver": data["transport_driver"],
            "spf_verified": bool(data.get("spf_verified", False)),
            "dkim_verified": bool(data.get("dkim_verified", False)),
            "dmarc_verified": bool(data.get("dmarc_verified", False)),
            "is_active": bool(data.get("is_active", True)),
            "created_at": now,
            "updated_at": now,
        }
        self.email_domains[dom_id] = record
        return copy.deepcopy(record)

    def list_email_templates(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(t) for t in self.email_templates.values()]

    def get_email_template(self, template_key: str) -> dict[str, Any] | None:
        tpl = self.email_templates.get(template_key)
        return copy.deepcopy(tpl) if tpl else None

    def create_email_template(self, data: dict[str, Any]) -> dict[str, Any]:
        key = data["template_key"].strip()
        if key in self.email_templates:
            raise FileExistsError("duplicate_template")
        now = utcnow()
        record: dict[str, Any] = {
            "id": data.get("id") or uuid4(),
            "template_key": key,
            "audience": data["audience"],
            "subject_template": data["subject_template"],
            "html_template": data["html_template"],
            "text_template": data["text_template"],
            "is_active": bool(data.get("is_active", True)),
            "created_at": now,
            "updated_at": now,
        }
        self.email_templates[key] = record
        return copy.deepcopy(record)

    def list_email_suppressions(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(s) for s in self.email_suppressions.values()]

    def is_email_suppressed(self, email: str) -> bool:
        target = email.strip().lower()
        return any(s["email"] == target for s in self.email_suppressions.values())

    def create_email_suppression(self, data: dict[str, Any]) -> dict[str, Any]:
        target = data["email"].strip().lower()
        for existing in self.email_suppressions.values():
            if existing["email"] == target:
                return copy.deepcopy(existing)
        sup_id = uuid4()
        record: dict[str, Any] = {
            "id": sup_id,
            "email": target,
            "reason": data["reason"],
            "created_by": data.get("created_by"),
            "created_at": utcnow(),
        }
        self.email_suppressions[sup_id] = record
        return copy.deepcopy(record)

    def delete_email_suppression(self, suppression_id: UUID) -> bool:
        return self.email_suppressions.pop(suppression_id, None) is not None

    def get_email_queue_by_idempotency_key(self, key: str) -> dict[str, Any] | None:
        for row in self.email_queue.values():
            if row["idempotency_key"] == key:
                return copy.deepcopy(row)
        return None

    def create_email_queue_entry(self, data: dict[str, Any]) -> dict[str, Any]:
        existing = self.get_email_queue_by_idempotency_key(data["idempotency_key"])
        if existing:
            raise FileExistsError("duplicate_idempotency_key")
        now = utcnow()
        entry_id = uuid4()
        record: dict[str, Any] = {
            "id": entry_id,
            "brand_profile_id": data.get("brand_profile_id"),
            "template_key": data["template_key"],
            "audience": data["audience"],
            "intended_recipient": data["intended_recipient"].strip().lower(),
            "actual_recipient": data["actual_recipient"].strip().lower(),
            "redirected_to_staging": bool(data.get("redirected_to_staging", False)),
            "idempotency_key": data["idempotency_key"],
            "status": data.get("status", "QUEUED"),
            "provider_message_id": data.get("provider_message_id"),
            "error_message": data.get("error_message"),
            "sent_at": data.get("sent_at"),
            "created_at": now,
            "updated_at": now,
        }
        self.email_queue[entry_id] = record
        return copy.deepcopy(record)

    def update_email_queue_entry(
        self, entry_id: UUID, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        row = self.email_queue.get(entry_id)
        if not row:
            return None
        for key, value in updates.items():
            if key in row and key != "id":
                row[key] = value
        row["updated_at"] = utcnow()
        return copy.deepcopy(row)

    def list_email_queue(self, *, limit: int = 100) -> list[dict[str, Any]]:
        rows = sorted(
            self.email_queue.values(),
            key=lambda r: r["created_at"],
            reverse=True,
        )
        return [copy.deepcopy(r) for r in rows[:limit]]
