"""Cloudflare R2 presigned URL helper (TTL 5-15 min, strict brand prefix isolation)."""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import quote, urlencode, urlsplit
from uuid import UUID, uuid4

from app.core.config import Settings

MIN_TTL_SECONDS = 300
MAX_TTL_SECONDS = 900

RETENTION_DAYS: dict[str, int] = {
    "PREVIEW_30D": 30,
    "RAW_INPUT_90D_POST_PUB": 90,
    "FINAL_PACKAGE_24M": 730,
}

UNSAFE_CHARS_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    leaf = filename.replace("\\", "/").split("/")[-1].strip()
    leaf = leaf.replace("..", "")
    cleaned = UNSAFE_CHARS_RE.sub("-", leaf).strip("-. ")
    return cleaned[:120] or "arquivo"


def build_brand_r2_key(
    brand_profile_id: UUID,
    retention_class: str,
    filename: str,
) -> str:
    safe_name = sanitize_filename(filename)
    class_segment = retention_class.strip().lower()
    return f"brands/{brand_profile_id}/{class_segment}/{uuid4()}/{safe_name}"


def assert_r2_key_belongs_to_brand(r2_key: str, brand_profile_id: UUID) -> bool:
    normalized = r2_key.replace("\\", "/").lstrip("/")
    if ".." in normalized.split("/"):
        return False
    return normalized.startswith(f"brands/{brand_profile_id}/")


def _sign(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def _sigv4_presign(
    *,
    method: str,
    endpoint: str,
    bucket: str,
    r2_key: str,
    access_key_id: str,
    secret_access_key: str,
    ttl_seconds: int,
) -> str:
    now = datetime.now(UTC)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    region = "auto"
    service = "s3"

    parsed = urlsplit(endpoint.rstrip("/"))
    host = parsed.netloc
    canonical_uri = f"/{quote(bucket, safe='')}/{quote(r2_key, safe='/')}"
    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"

    query_params = {
        "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
        "X-Amz-Credential": f"{access_key_id}/{credential_scope}",
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(ttl_seconds),
        "X-Amz-SignedHeaders": "host",
    }
    canonical_query = urlencode(sorted(query_params.items()), quote_via=quote)
    canonical_headers = f"host:{host}\n"
    canonical_request = "\n".join(
        [
            method.upper(),
            canonical_uri,
            canonical_query,
            canonical_headers,
            "host",
            "UNSIGNED-PAYLOAD",
        ]
    )
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )

    k_date = _sign(f"AWS4{secret_access_key}".encode(), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    k_signing = _sign(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    return f"{parsed.scheme}://{host}{canonical_uri}?{canonical_query}&X-Amz-Signature={signature}"


def generate_presigned_url(
    *,
    method: Literal["PUT", "GET"],
    r2_key: str,
    ttl_seconds: int,
    content_type: str | None,
    settings: Settings,
) -> dict[str, Any]:
    if not (MIN_TTL_SECONDS <= ttl_seconds <= MAX_TTL_SECONDS):
        raise ValueError("ttl_out_of_range")

    endpoint = settings.r2_endpoint.strip()
    if not endpoint and settings.r2_account_id.strip():
        endpoint = f"https://{settings.r2_account_id.strip()}.r2.cloudflarestorage.com"

    has_r2 = bool(
        endpoint
        and settings.r2_bucket_name.strip()
        and settings.r2_access_key_id.strip()
        and settings.r2_secret_access_key.strip()
    )

    if has_r2:
        url = _sigv4_presign(
            method=method,
            endpoint=endpoint,
            bucket=settings.r2_bucket_name.strip(),
            r2_key=r2_key,
            access_key_id=settings.r2_access_key_id.strip(),
            secret_access_key=settings.r2_secret_access_key.strip(),
            ttl_seconds=ttl_seconds,
        )
        mode = "r2_sigv4"
    else:
        digest = hashlib.sha256(f"{method}:{r2_key}:{ttl_seconds}".encode()).hexdigest()[:16]
        params: dict[str, str] = {"expires": str(ttl_seconds), "sig": digest}
        if content_type:
            params["content_type"] = content_type
        url = f"https://r2-preview.local/{quote(r2_key, safe='/')}?{urlencode(params)}"
        mode = "local_preview"

    return {
        "r2_key": r2_key,
        "url": url,
        "method": method,
        "expires_in_seconds": ttl_seconds,
        "mode": mode,
    }
