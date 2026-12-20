#!/usr/bin/env python3
"""Secret & password-in-transit gate for GADAP Studio (stdlib only).

Verifies:
1. No real .env file (other than .env.example) is tracked in git.
2. No hardcoded private keys, JWTs, cloud access keys, Supabase service-role
   keys, or password-in-transit fields in invite/email payloads exist in repo files.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".pnpm-store",
    ".next",
    "out",
    "dist",
    "build",
    ".turbo",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "tmp",
}

SKIP_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".woff",
    ".woff2",
    ".mp4",
    ".mov",
    ".zip",
    ".pyc",
}

SKIP_FILENAMES = {
    ".env.example",
    "check_secrets.py",
    "pnpm-lock.yaml",
    "package-lock.json",
}

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private key block",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
    ),
    (
        "hardcoded JWT token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    ),
    (
        "AWS/R2 access key id",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "hardcoded Supabase service role key",
        re.compile(r"(?i)SUPABASE_SERVICE_ROLE_KEY\s*[:=]\s*['\"]?[A-Za-z0-9._-]{20,}"),
    ),
    (
        "hardcoded Supabase secret key",
        re.compile(r"\bsb_secret_[A-Za-z0-9_-]{16,}\b"),
    ),
    (
        "hardcoded SMTP/API password or secret",
        re.compile(
            r"(?i)\b(?:SMTP_APP_PASSWORD|META_APP_SECRET|R2_SECRET_ACCESS_KEY|MS_GRAPH_CLIENT_SECRET|EMAIL_API_KEY)"
            r"\s*[:=]\s*['\"][^\s'\"]{12,}['\"]"
        ),
    ),
    (
        "password-in-transit field in invite/email payload",
        re.compile(
            r"(?i)\b(?:temp_password|temporary_password|plain_password|senha_temporaria|senha_provisoria)\b\s*[:=]"
        ),
    ),
)


def scan_text(text: str, source_name: str) -> list[str]:
    findings: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(f"{source_name}:{line_no}: detected {label}")
    return findings


def check_tracked_env_files() -> list[str]:
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return []

    if result.returncode != 0:
        return []

    findings: list[str] = []
    for line in result.stdout.splitlines():
        rel = line.strip()
        name = Path(rel).name
        if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
            findings.append(f"{rel}: tracked environment file is forbidden in git")
    return findings


def run_self_test() -> int:
    # Build synthetic fixtures dynamically so this file never triggers its own scanner.
    fake_priv = "-----BEGIN " + "PRIVATE KEY-----"
    fake_jwt = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "signatureValue12345"
    fake_aws = "AKIA" + "0123456789ABCDEF"
    fake_srk = "SUPABASE_SERVICE_ROLE_KEY=" + "syntheticServiceRoleKey123456"
    fake_sb_secret = "sb_" + "secret_" + "syntheticSecretKeyValue1234"
    fake_smtp = 'SMTP_APP_PASSWORD = "' + "syntheticPass1234" + '"'
    fake_pwd_transit = "senha_temporaria = 'abc'"

    bad_samples = (
        fake_priv,
        fake_jwt,
        fake_aws,
        fake_srk,
        fake_sb_secret,
        fake_smtp,
        fake_pwd_transit,
    )
    for sample in bad_samples:
        if not scan_text(sample, "self-test"):
            print(f"[FAIL] self-test missed secret sample starting with {sample[:12]!r}", file=sys.stderr)
            return 1

    good_samples = (
        "SUPABASE_SERVICE_ROLE_KEY=",
        "SMTP_APP_PASSWORD=os.environ.get('SMTP_APP_PASSWORD', '')",
        "invite_token_hash = hashlib.sha256(token.encode()).hexdigest()",
    )
    for sample in good_samples:
        hits = scan_text(sample, "self-test")
        if hits:
            print(f"[FAIL] self-test falsely flagged clean sample: {hits}", file=sys.stderr)
            return 1

    print("[OK] check_secrets.py self-test passed.")
    return 0


def should_skip(path: Path) -> bool:
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    if path.name in SKIP_FILENAMES:
        return True
    if (path.name == ".env" or path.name.startswith(".env.")) and path.name != ".env.example":
        # Tracked env files are strictly enforced by check_tracked_env_files().
        return True
    if path.suffix.lower() in SKIP_EXTENSIONS:
        return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="GADAP Studio secrets & password-in-transit gate")
    parser.add_argument("--self-test", action="store_true", help="Run built-in tests")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    findings: list[str] = []
    findings.extend(check_tracked_env_files())

    files_scanned = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if should_skip(path):
                continue
            files_scanned += 1
            rel = path.relative_to(ROOT).as_posix()
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            findings.extend(scan_text(content, rel))

    if findings:
        print("[FAIL] Secret / password-in-transit violations found:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"[OK] check_secrets.py passed ({files_scanned} files scanned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
