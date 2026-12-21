"""Cloudflare R2 uploader adapters with brand-scoped keys and retention classes."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol
from uuid import UUID

import httpx

RetentionClass = Literal["PREVIEW_30D", "RAW_INPUT_90D_POST_PUB", "FINAL_PACKAGE_24M"]

RETENTION_DAYS: dict[RetentionClass, int] = {
    "PREVIEW_30D": 30,
    "RAW_INPUT_90D_POST_PUB": 90,
    "FINAL_PACKAGE_24M": 730,
}


def compute_retention_expiry(
    retention_class: RetentionClass,
    *,
    base_utc: datetime | None = None,
) -> datetime:
    now = base_utc or datetime.now(UTC)
    return now + timedelta(days=RETENTION_DAYS[retention_class])


def build_brand_r2_key(
    brand_profile_id: UUID | str,
    folder: str,
    filename: str,
) -> str:
    safe_brand = str(UUID(str(brand_profile_id)))
    safe_folder = folder.strip("/").replace("..", "")
    safe_name = Path(filename).name.replace("..", "")
    if not safe_folder or not safe_name:
        raise ValueError("Invalid R2 key segment.")
    return f"brands/{safe_brand}/{safe_folder}/{safe_name}"


@dataclass(frozen=True)
class R2UploadResult:
    r2_key: str
    retention_class: RetentionClass
    expires_at: datetime
    file_size_bytes: int
    sha256_checksum: str


class R2Uploader(Protocol):
    def upload_file(
        self,
        *,
        brand_profile_id: UUID | str,
        r2_key: str,
        local_path: Path,
        content_type: str,
        retention_class: RetentionClass,
    ) -> R2UploadResult: ...


def _assert_brand_key(brand_profile_id: UUID | str, r2_key: str) -> None:
    expected_prefix = f"brands/{UUID(str(brand_profile_id))}/"
    if not r2_key.startswith(expected_prefix) or ".." in r2_key:
        raise ValueError("R2 key does not belong to the active brand scope.")


class InMemoryR2Uploader:
    """Offline R2 store for deterministic CI and unit tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.metadata: dict[str, R2UploadResult] = {}

    def upload_file(
        self,
        *,
        brand_profile_id: UUID | str,
        r2_key: str,
        local_path: Path,
        content_type: str,
        retention_class: RetentionClass,
    ) -> R2UploadResult:
        del content_type
        _assert_brand_key(brand_profile_id, r2_key)
        data = local_path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        res = R2UploadResult(
            r2_key=r2_key,
            retention_class=retention_class,
            expires_at=compute_retention_expiry(retention_class),
            file_size_bytes=len(data),
            sha256_checksum=sha,
        )
        self.objects[r2_key] = data
        self.metadata[r2_key] = res
        return res


class SigV4R2Uploader:
    """Minimal S3 SigV4 PUT uploader targeting Cloudflare R2."""

    def __init__(
        self,
        *,
        endpoint: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.bucket_name = bucket_name
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key

    def _sign(self, key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    def upload_file(
        self,
        *,
        brand_profile_id: UUID | str,
        r2_key: str,
        local_path: Path,
        content_type: str,
        retention_class: RetentionClass,
    ) -> R2UploadResult:
        _assert_brand_key(brand_profile_id, r2_key)
        data = local_path.read_bytes()
        payload_hash = hashlib.sha256(data).hexdigest()
        now = datetime.now(UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        region = "auto"
        service = "s3"
        host = httpx.URL(self.endpoint).host
        canonical_uri = f"/{self.bucket_name}/{r2_key.lstrip('/')}"
        canonical_headers = (
            f"content-type:{content_type}\n"
            f"host:{host}\n"
            f"x-amz-content-sha256:{payload_hash}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "content-type;host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            ["PUT", canonical_uri, "", canonical_headers, signed_headers, payload_hash]
        )
        scope = f"{date_stamp}/{region}/{service}/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        k_date = self._sign(f"AWS4{self.secret_access_key}".encode(), date_stamp)
        k_region = self._sign(k_date, region)
        k_service = self._sign(k_region, service)
        k_signing = self._sign(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        auth_header = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        url = f"{self.endpoint}{canonical_uri}"
        resp = httpx.put(
            url,
            content=data,
            headers={
                "Content-Type": content_type,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
                "Authorization": auth_header,
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        return R2UploadResult(
            r2_key=r2_key,
            retention_class=retention_class,
            expires_at=compute_retention_expiry(retention_class, base_utc=now),
            file_size_bytes=len(data),
            sha256_checksum=payload_hash,
        )
