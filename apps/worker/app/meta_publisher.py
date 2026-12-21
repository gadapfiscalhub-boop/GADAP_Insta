"""Meta Graph API publisher adapter — hard-blocked outside `production`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from app.user_messages import catalog as msg


class MetaEnvironmentBlockedError(PermissionError):
    """Raised when attempting real Instagram publishing outside `production`."""


class MetaPublishError(RuntimeError):
    """Raised when Meta Graph API returns a transient or permanent failure."""


@dataclass(frozen=True)
class MetaPublishResult:
    external_id: str
    idempotency_key: str


class MetaGraphPublisher(Protocol):
    def publish_media(
        self,
        *,
        app_env: str,
        idempotency_key: str,
        content_format: str,
        caption: str,
        media_url: str,
        access_token: str,
    ) -> MetaPublishResult: ...


class HttpMetaGraphPublisher:
    """Real Meta Graph API client strictly blocked outside `production`."""

    def __init__(self, *, api_version: str = "v21.0", ig_user_id: str = "") -> None:
        self.api_version = api_version
        self.ig_user_id = ig_user_id

    def publish_media(
        self,
        *,
        app_env: str,
        idempotency_key: str,
        content_format: str,
        caption: str,
        media_url: str,
        access_token: str,
    ) -> MetaPublishResult:
        if app_env != "production":
            raise MetaEnvironmentBlockedError(msg.WORKER_META_BLOCKED_NON_PROD)
        if not self.ig_user_id or not access_token:
            raise MetaPublishError("meta_credentials_missing")

        base = f"https://graph.facebook.com/{self.api_version}/{self.ig_user_id}"
        payload = {"caption": caption, "access_token": access_token}
        if content_format == "REEL":
            payload["media_type"] = "REELS"
            payload["video_url"] = media_url
        elif content_format == "STORY":
            payload["media_type"] = "STORIES"
            payload["video_url"] = media_url
        else:
            payload["image_url"] = media_url

        try:
            create_resp = httpx.post(f"{base}/media", data=payload, timeout=30.0)
            create_resp.raise_for_status()
            creation_id = str(create_resp.json().get("id") or "")
            if not creation_id:
                raise MetaPublishError("meta_missing_creation_id")

            pub_resp = httpx.post(
                f"{base}/media_publish",
                data={"creation_id": creation_id, "access_token": access_token},
                timeout=30.0,
            )
            pub_resp.raise_for_status()
            external_id = str(pub_resp.json().get("id") or creation_id)
            return MetaPublishResult(external_id=external_id, idempotency_key=idempotency_key)
        except httpx.HTTPError as exc:
            raise MetaPublishError(f"meta_http_error:{type(exc).__name__}") from exc


class MockMetaGraphPublisher:
    """Offline idempotent Meta Graph API mock honoring non-production hard block."""

    def __init__(self, *, should_fail: bool = False, fail_code: str = "meta_timeout") -> None:
        self.should_fail = should_fail
        self.fail_code = fail_code
        self.published: dict[str, MetaPublishResult] = {}
        self.attempts: int = 0

    def publish_media(
        self,
        *,
        app_env: str,
        idempotency_key: str,
        content_format: str,
        caption: str,
        media_url: str,
        access_token: str,
    ) -> MetaPublishResult:
        del content_format, caption, media_url, access_token
        if app_env != "production":
            raise MetaEnvironmentBlockedError(msg.WORKER_META_BLOCKED_NON_PROD)
        self.attempts += 1
        if idempotency_key in self.published:
            return self.published[idempotency_key]
        if self.should_fail:
            raise MetaPublishError(self.fail_code)
        res = MetaPublishResult(
            external_id=f"ig_{idempotency_key[:16]}",
            idempotency_key=idempotency_key,
        )
        self.published[idempotency_key] = res
        return res
