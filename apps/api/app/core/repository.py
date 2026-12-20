"""Repository protocol and implementations (InMemory + PostgreSQL RLS)."""

from __future__ import annotations

import copy
import re
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID, uuid4

from app.core.logging_sanitizer import sanitize_metadata

CNPJ_RE = re.compile(r"^[A-Z0-9]{14}$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def utcnow() -> datetime:
    return datetime.now(UTC)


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
            "monthly_render_cap": data.get("monthly_render_cap", 100),
            "monthly_revision_cap": data.get("monthly_revision_cap", 50),
            "created_at": now,
            "updated_at": now,
        }
        self.brands[brand_id] = record
        return copy.deepcopy(record)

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
