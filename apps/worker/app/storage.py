"""Multi-tenant local filesystem sandbox for programmatic Reel rendering."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from uuid import UUID

BRAND_SUBDIRS: tuple[str, ...] = (
    "raw_media",
    "style_references",
    "style_sheets",
    "temp_work",
    "exports",
)


class StorageSecurityError(ValueError):
    """Raised when a brand ID or path attempts traversal outside the sandbox."""


class DiskQuotaExceededError(RuntimeError):
    """Raised when a brand directory would exceed its configured local disk quota."""


class BrandStorageSandbox:
    """Enforces strict `{root}/{brand_id}/...` isolation and temp cleanup."""

    def __init__(self, root: Path, *, max_brand_disk_bytes: int = 536_870_912) -> None:
        self.root = root.resolve()
        self.max_brand_disk_bytes = max(1, int(max_brand_disk_bytes))
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def normalize_brand_id(brand_id: UUID | str) -> str:
        try:
            return str(UUID(str(brand_id)))
        except (ValueError, TypeError) as exc:
            raise StorageSecurityError("Invalid brand identifier for storage sandbox.") from exc

    def brand_root(self, brand_id: UUID | str) -> Path:
        norm = self.normalize_brand_id(brand_id)
        candidate = (self.root / norm).resolve()
        if candidate.parent != self.root:
            raise StorageSecurityError("Brand root escaped storage sandbox.")
        return candidate

    def ensure_brand_layout(self, brand_id: UUID | str) -> dict[str, Path]:
        base = self.brand_root(brand_id)
        base.mkdir(parents=True, exist_ok=True)
        paths: dict[str, Path] = {}
        for sub in BRAND_SUBDIRS:
            folder = (base / sub).resolve()
            if not folder.is_relative_to(base):
                raise StorageSecurityError(f"Subdirectory escaped brand sandbox: {sub}")
            folder.mkdir(parents=True, exist_ok=True)
            paths[sub] = folder
        return paths

    def resolve_brand_path(
        self, brand_id: UUID | str, category: str, relative_name: str
    ) -> Path:
        if category not in BRAND_SUBDIRS:
            raise StorageSecurityError(f"Unsupported storage category: {category}")
        if not relative_name or "\x00" in relative_name:
            raise StorageSecurityError("Invalid relative media filename.")
        base = self.brand_root(brand_id)
        cat_dir = (base / category).resolve()
        if not cat_dir.is_relative_to(base):
            raise StorageSecurityError("Category path escaped brand sandbox.")
        raw_rel = Path(relative_name)
        if raw_rel.is_absolute():
            raise StorageSecurityError("Absolute paths are forbidden inside brand sandbox.")
        target = (cat_dir / raw_rel).resolve()
        if not target.is_relative_to(cat_dir) or target == cat_dir:
            raise StorageSecurityError("Path traversal blocked inside brand sandbox.")
        return target

    def brand_disk_usage_bytes(self, brand_id: UUID | str) -> int:
        base = self.brand_root(brand_id)
        if not base.exists():
            return 0
        total = 0
        for item in base.rglob("*"):
            if item.is_file():
                try:
                    total += item.stat().st_size
                except OSError:
                    continue
        return total

    def assert_quota(self, brand_id: UUID | str, additional_bytes: int) -> None:
        if additional_bytes < 0:
            return
        used = self.brand_disk_usage_bytes(brand_id)
        if used + additional_bytes > self.max_brand_disk_bytes:
            raise DiskQuotaExceededError(
                f"Brand disk quota exceeded ({used + additional_bytes} > "
                f"{self.max_brand_disk_bytes} bytes)."
            )

    def write_bytes(
        self,
        brand_id: UUID | str,
        category: str,
        relative_name: str,
        data: bytes,
    ) -> Path:
        self.ensure_brand_layout(brand_id)
        self.assert_quota(brand_id, len(data))
        target = self.resolve_brand_path(brand_id, category, relative_name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def job_temp_dir(self, brand_id: UUID | str, job_id: UUID | str) -> Path:
        self.ensure_brand_layout(brand_id)
        safe_job = self.normalize_brand_id(job_id)
        target = self.resolve_brand_path(brand_id, "temp_work", safe_job)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def cleanup_temp_work(self, brand_id: UUID | str, job_id: UUID | str) -> bool:
        safe_job = self.normalize_brand_id(job_id)
        target = self.resolve_brand_path(brand_id, "temp_work", safe_job)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
            return True
        return False

    def cleanup_orphan_temp_work(self, *, max_age_seconds: int = 3600) -> int:
        """Clean crashed/stale `temp_work/{job_id}` folders on worker startup."""
        cutoff = time.time() - max(0, max_age_seconds)
        removed = 0
        if not self.root.exists():
            return 0
        for brand_dir in self.root.iterdir():
            if not brand_dir.is_dir():
                continue
            temp_root = brand_dir / "temp_work"
            if not temp_root.is_dir():
                continue
            for entry in list(temp_root.iterdir()):
                try:
                    mtime = entry.stat().st_mtime
                except OSError:
                    continue
                if mtime <= cutoff:
                    if entry.is_dir():
                        shutil.rmtree(entry, ignore_errors=True)
                    else:
                        entry.unlink(missing_ok=True)
                    removed += 1
        return removed
