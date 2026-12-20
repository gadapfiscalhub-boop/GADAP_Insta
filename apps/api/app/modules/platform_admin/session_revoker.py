"""Session revocation adapters for the Platform Admin Kill Switch."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID

import httpx

from app.core.config import Settings
from app.core.repository import PlatformRepository


@dataclass(frozen=True)
class RevocationOutcome:
    scope: str
    revoked_after_ts: int
    external_revoked: bool


class SessionRevoker(ABC):
    @abstractmethod
    def revoke(
        self,
        *,
        scope: str,
        repo: PlatformRepository,
        user_id: UUID | None = None,
        brand_profile_id: UUID | None = None,
    ) -> RevocationOutcome:
        """Immediately revoke active sessions for the given scope."""


class InMemorySessionRevoker(SessionRevoker):
    """Records revocation cutoffs directly in the repository (used in tests & dev)."""

    def revoke(
        self,
        *,
        scope: str,
        repo: PlatformRepository,
        user_id: UUID | None = None,
        brand_profile_id: UUID | None = None,
    ) -> RevocationOutcome:
        cutoff = int(time.time())
        repo.revoke_sessions(
            scope=scope,
            revoked_after_ts=cutoff,
            user_id=user_id,
            brand_profile_id=brand_profile_id,
        )
        return RevocationOutcome(scope=scope, revoked_after_ts=cutoff, external_revoked=False)


class SupabaseAdminSessionRevoker(SessionRevoker):
    """Combines repository cutoff checks with Supabase Auth Admin revocation when configured."""

    def __init__(self, settings: Settings, http_client: httpx.Client | None = None) -> None:
        self.settings = settings
        self._http_client = http_client

    def revoke(
        self,
        *,
        scope: str,
        repo: PlatformRepository,
        user_id: UUID | None = None,
        brand_profile_id: UUID | None = None,
    ) -> RevocationOutcome:
        cutoff = int(time.time())
        repo.revoke_sessions(
            scope=scope,
            revoked_after_ts=cutoff,
            user_id=user_id,
            brand_profile_id=brand_profile_id,
        )
        external_revoked = False
        if (
            scope == "USER"
            and user_id is not None
            and self.settings.supabase_url
            and self.settings.supabase_service_role_key
        ):
            own_client = self._http_client is None
            client = self._http_client or httpx.Client()
            try:
                base = self.settings.supabase_url.rstrip("/")
                url = f"{base}/auth/v1/admin/users/{user_id}/logout"
                headers = {
                    "apikey": self.settings.supabase_service_role_key,
                    "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                }
                resp = client.post(url, headers=headers, timeout=10.0)
                external_revoked = resp.status_code < 300
            finally:
                if own_client:
                    client.close()

        return RevocationOutcome(
            scope=scope,
            revoked_after_ts=cutoff,
            external_revoked=external_revoked,
        )
