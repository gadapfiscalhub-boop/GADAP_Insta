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
    def list_billing_periods(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...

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

    # Schedules & render jobs (for clean offboarding cascade)
    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_schedules(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def cancel_future_schedules(self, brand_profile_id: UUID) -> int: ...
    def create_render_job(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_render_jobs(self, brand_profile_id: UUID) -> list[dict[str, Any]]: ...
    def cancel_active_render_jobs(self, brand_profile_id: UUID, reason: str) -> int: ...

    # Notifications (client_visible defaults to False)
    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def list_notifications(
        self, brand_profile_id: UUID, *, client_only: bool = False
    ) -> list[dict[str, Any]]: ...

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
        self.lgpd_consents: dict[UUID, dict[str, Any]] = {}
        self.brand_integrations: dict[tuple[UUID, str], dict[str, Any]] = {}
        self.schedules: dict[UUID, dict[str, Any]] = {}
        self.render_jobs: dict[UUID, dict[str, Any]] = {}
        self.notifications: list[dict[str, Any]] = []
        self.external_api_cache: dict[str, dict[str, Any]] = {}
        self.health_heartbeats: dict[str, dict[str, Any]] = {}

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

    def create_billing_period(self, data: dict[str, Any]) -> dict[str, Any]:
        period_id = data.get("id") or uuid4()
        record = {
            "id": period_id,
            "brand_profile_id": data["brand_profile_id"],
            "billing_month": data["billing_month"],
            "status": data.get("status", "ESTIMATED"),
            "total_client_price_cents": int(data.get("total_client_price_cents", 0)),
            "closed_at": data.get("closed_at"),
            "created_at": utcnow(),
        }
        self.billing_periods[period_id] = record
        return copy.deepcopy(record)

    def list_billing_periods(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(p)
            for p in self.billing_periods.values()
            if p["brand_profile_id"] == brand_profile_id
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

    # -- Schedules & render jobs (for clean offboarding cascade) -----------------
    def create_schedule(self, data: dict[str, Any]) -> dict[str, Any]:
        sid = data.get("id") or uuid4()
        record = {
            "id": sid,
            "brand_profile_id": data["brand_profile_id"],
            "status": data.get("status", "SCHEDULED"),
            "scheduled_at_utc": data.get("scheduled_at_utc", utcnow() + timedelta(days=1)),
        }
        self.schedules[sid] = record
        return copy.deepcopy(record)

    def list_schedules(self, brand_profile_id: UUID) -> list[dict[str, Any]]:
        return [
            copy.deepcopy(s)
            for s in self.schedules.values()
            if s["brand_profile_id"] == brand_profile_id
        ]

    def cancel_future_schedules(self, brand_profile_id: UUID) -> int:
        count = 0
        for s in self.schedules.values():
            if (
                s["brand_profile_id"] == brand_profile_id
                and s["status"] in ("SCHEDULED", "PUBLISHING", "PAUSED_ON_EDIT")
            ):
                s["status"] = "CANCELLED"
                count += 1
        return count

    def create_render_job(self, data: dict[str, Any]) -> dict[str, Any]:
        jid = data.get("id") or uuid4()
        record = {
            "id": jid,
            "brand_profile_id": data["brand_profile_id"],
            "status": data.get("status", "QUEUED"),
            "cancel_reason": None,
        }
        self.render_jobs[jid] = record
        return copy.deepcopy(record)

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

    # -- Notifications -----------------------------------------------------------
    def create_notification(self, data: dict[str, Any]) -> dict[str, Any]:
        record: dict[str, Any] = {
            "id": uuid4(),
            "brand_profile_id": data["brand_profile_id"],
            "category": data.get("category", "SYSTEM"),
            "title": data["title"],
            "body": data.get("body", ""),
            # Governance rule: client_visible MUST default to False
            "client_visible": bool(data.get("client_visible", False)),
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
        return rows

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
