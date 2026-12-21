"""Tests for multi-tenant storage isolation, quotas, orphan cleanup & media validation."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import pytest
from app.media_validator import MediaValidationError, validate_media_file
from app.storage import (
    BrandStorageSandbox,
    DiskQuotaExceededError,
    StorageSecurityError,
)


def test_storage_sandbox_isolation_and_path_traversal(tmp_path: Path) -> None:
    sandbox = BrandStorageSandbox(tmp_path, max_brand_disk_bytes=1024 * 1024)
    brand_a = uuid4()
    brand_b = uuid4()

    path_a = sandbox.write_bytes(brand_a, "raw_media", "clip.mp4", b"hello")
    assert path_a.is_file()
    assert str(brand_a) in str(path_a)
    assert str(brand_b) not in str(path_a)

    with pytest.raises(StorageSecurityError):
        sandbox.resolve_brand_path(brand_a, "raw_media", f"../../{brand_b}/raw_media/secret.mp4")

    with pytest.raises(StorageSecurityError):
        sandbox.normalize_brand_id("../etc/passwd")

    with pytest.raises(StorageSecurityError):
        sandbox.resolve_brand_path(brand_a, "invalid_cat", "file.mp4")


def test_storage_quota_and_orphan_temp_cleanup(tmp_path: Path) -> None:
    sandbox = BrandStorageSandbox(tmp_path, max_brand_disk_bytes=20)
    brand_id = uuid4()
    job_old = uuid4()
    job_fresh = uuid4()

    sandbox.write_bytes(brand_id, "raw_media", "a.bin", b"0123456789")
    with pytest.raises(DiskQuotaExceededError):
        sandbox.write_bytes(brand_id, "raw_media", "b.bin", b"01234567890")

    old_dir = sandbox.job_temp_dir(brand_id, job_old)
    fresh_dir = sandbox.job_temp_dir(brand_id, job_fresh)
    past = time.time() - 7200
    os.utime(old_dir, (past, past))

    removed = sandbox.cleanup_orphan_temp_work(max_age_seconds=3600)
    assert removed == 1
    assert not old_dir.exists()
    assert fresh_dir.exists()


def test_media_validator_magic_bytes_spoof_and_timeout(tmp_path: Path) -> None:
    mp4 = tmp_path / "video.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41")

    def fake_probe(cmd: list[str], timeout: int) -> dict[str, object]:
        assert "-show_streams" in cmd
        assert timeout == 5
        return {
            "format": {"duration": "12.5"},
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 1080,
                    "height": 1920,
                }
            ],
        }

    res = validate_media_file(
        mp4,
        timeout_seconds=5,
        declared_mime="video/mp4",
        probe_runner=fake_probe,
    )
    assert res.detected_mime == "video/mp4"
    assert res.width == 1080
    assert res.height == 1920
    assert len(res.sha256_checksum) == 64

    # Executable spoofed as .mp4 must fail
    spoof = tmp_path / "spoof.mp4"
    spoof.write_bytes(b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff")
    with pytest.raises(MediaValidationError):
        validate_media_file(spoof, probe_runner=fake_probe)

    # ffprobe timeout must fail cleanly
    def slow_probe(_cmd: list[str], _timeout: int) -> dict[str, object]:
        raise subprocess.TimeoutExpired(cmd="ffprobe", timeout=5)

    with pytest.raises(MediaValidationError):
        validate_media_file(mp4, timeout_seconds=5, probe_runner=slow_probe)
