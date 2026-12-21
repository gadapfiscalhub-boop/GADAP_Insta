#!/usr/bin/env python3
"""Pre-flight environment health-check for the GADAP Studio Programmatic Video Worker."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

WORKER_ROOT = Path(__file__).resolve().parent.parent
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from app.config import WorkerSettings  # noqa: E402


def _check_binary(name_or_path: str) -> dict[str, Any]:
    resolved = shutil.which(name_or_path)
    if not resolved:
        return {"available": False, "path": None, "version": None}
    version_line: str | None = None
    try:
        proc = subprocess.run(
            [resolved, "-version"],
            shell=False,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        first = (proc.stdout or proc.stderr or "").splitlines()
        version_line = first[0][:160] if first else None
    except Exception:
        version_line = None
    return {"available": True, "path": resolved, "version": version_line}


def _check_python_module(module_name: str) -> dict[str, Any]:
    spec = importlib.util.find_spec(module_name)
    return {"available": spec is not None, "module": module_name}


def _check_storage_root(root_path: Path) -> dict[str, Any]:
    try:
        root_path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=root_path, prefix=".health_", delete=True) as tmp:
            tmp.write(b"ok")
            tmp.flush()
        usage = shutil.disk_usage(root_path)
        return {
            "writable": True,
            "path": str(root_path),
            "free_bytes": usage.free,
            "total_bytes": usage.total,
        }
    except Exception as exc:
        return {
            "writable": False,
            "path": str(root_path),
            "error": str(exc)[:200],
        }


def run_health_check(settings: WorkerSettings | None = None) -> dict[str, Any]:
    cfg = settings or WorkerSettings()
    binaries = {
        "ffmpeg": _check_binary(cfg.ffmpeg_path),
        "ffprobe": _check_binary(cfg.ffprobe_path),
    }
    packages = {
        "edge_tts": _check_python_module("edge_tts"),
        "faster_whisper": _check_python_module("faster_whisper"),
        "pillow": _check_python_module("PIL"),
        "playwright": _check_python_module("playwright"),
    }
    storage = _check_storage_root(cfg.storage_root_path)

    required_ok = bool(
        binaries["ffmpeg"]["available"]
        and binaries["ffprobe"]["available"]
        and storage["writable"]
    )
    media_full_ready = bool(
        required_ok
        and packages["edge_tts"]["available"]
        and packages["faster_whisper"]["available"]
        and packages["pillow"]["available"]
    )

    return {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "python_version": sys.version.split()[0],
        "worker_id": cfg.worker_id,
        "app_env": cfg.app_env,
        "status": "READY" if media_full_ready else ("DEGRADED" if storage["writable"] else "ERROR"),
        "production_binaries_ready": required_ok,
        "media_stack_full_ready": media_full_ready,
        "binaries": binaries,
        "packages": packages,
        "storage": storage,
    }


def _record_heartbeat(cfg: WorkerSettings, report: dict[str, Any]) -> None:
    if not cfg.database_url:
        return
    import psycopg

    with psycopg.connect(cfg.database_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            failures = 0 if report["storage"]["writable"] else 1
            err = None if failures == 0 else "storage_root_not_writable"
            cur.execute(
                "SELECT app_worker.upsert_worker_heartbeat(%s, %s, %s, %s::jsonb);",
                (
                    "ffmpeg_worker",
                    failures,
                    err,
                    json.dumps(
                        {
                            "status": report["status"],
                            "python_version": report["python_version"],
                            "production_binaries_ready": report["production_binaries_ready"],
                            "media_stack_full_ready": report["media_stack_full_ready"],
                        }
                    ),
                ),
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="GADAP Studio worker health-check")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument(
        "--diagnostic",
        action="store_true",
        help="Always exit 0 after printing diagnostic report",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if production media binaries are missing",
    )
    parser.add_argument(
        "--record-heartbeat",
        action="store_true",
        help="Persist heartbeat via app_worker.upsert_worker_heartbeat",
    )
    args = parser.parse_args()

    cfg = WorkerSettings()
    report = run_health_check(cfg)

    if args.record_heartbeat:
        _record_heartbeat(cfg, report)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Worker Health Status: {report['status']} (Python {report['python_version']})")
        for name, info in report["binaries"].items():
            mark = "OK" if info["available"] else "MISSING"
            print(f"  [{mark}] binary:{name} -> {info['path'] or 'not found'}")
        for name, info in report["packages"].items():
            mark = "OK" if info["available"] else "MISSING"
            print(f"  [{mark}] pkg:{name}")
        st = report["storage"]
        print(f"  [{'OK' if st['writable'] else 'ERROR'}] storage:{st['path']}")

    if args.diagnostic:
        return 0
    if args.strict and not report["production_binaries_ready"]:
        return 1
    return 0 if report["storage"]["writable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
