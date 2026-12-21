#!/usr/bin/env python3
"""UX Writing gate for GADAP Studio (stdlib only).

Blocks internal documentation codes, raw database keys, and raw status/role
enums from appearing in user-facing UI code, email templates, notifications,
help content, and user-facing API error message catalogs.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TARGET_DIRS = (
    ROOT / "apps" / "web" / "src",
    ROOT / "apps" / "api" / "app" / "modules" / "email_hub" / "templates",
    ROOT / "apps" / "api" / "app" / "core" / "user_messages",
    ROOT / "apps" / "worker" / "app" / "user_messages",
    ROOT / "packages" / "shared" / "src" / "ux_copy",
)

SCAN_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".html", ".txt", ".md", ".json", ".py"}
IGNORE_MARKER_RE = re.compile(r"(?://|#)\s*ux-writing-ignore-line\b")

FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("internal module code (T-00..T-10)", re.compile(r"\bT-(?:00B?|0[1-9]|10)\b")),
    ("internal agent code (AG-01..AG-04)", re.compile(r"\bAG-0[1-4]\b")),
    ("internal QA code (QA-02/QA-03)", re.compile(r"\bQA-0[23]\b")),
    ("raw status enum PAUSED_ON_EDIT", re.compile(r"\bPAUSED_ON_EDIT\b")),
    ("raw status enum FAILED_FALLBACK", re.compile(r"\bFAILED_FALLBACK\b")),
    ("raw status enum PENDING_EDITORIAL", re.compile(r"\bPENDING_EDITORIAL\b")),
    ("raw status enum PENDING_FINAL", re.compile(r"\bPENDING_FINAL\b")),
    ("raw status enum DRAFT", re.compile(r"['\"`>]\s*DRAFT\s*['\"`<]")),
    ("raw status enum PUBLISHED", re.compile(r"['\"`>]\s*PUBLISHED\s*['\"`<]")),
    ("raw status enum REJECTED", re.compile(r"['\"`>]\s*REJECTED\s*['\"`<]")),
    ("raw role enum CLIENTE_PORTAL", re.compile(r"\bCLIENTE_PORTAL\b")),
    ("raw role enum ADMIN_MASTER", re.compile(r"\bADMIN_MASTER\b")),
    ("raw role enum SUPER_ADMIN", re.compile(r"\bSUPER_ADMIN\b")),
    ("raw technical key strict_four_eyes", re.compile(r"\bstrict_four_eyes\b")),
    ("raw technical key snapshot_hash", re.compile(r"\bsnapshot_hash\b")),
    ("raw technical key brand_profile_id", re.compile(r"\bbrand_profile_id\b")),
    ("raw technical key audit_logs", re.compile(r"\baudit_logs\b")),
    ("raw technical term aal2", re.compile(r"\baal2\b")),
)


def scan_text(text: str, source_name: str) -> list[str]:
    findings: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER_RE.search(line):
            continue
        for label, pattern in FORBIDDEN_PATTERNS:
            match = pattern.search(line)
            if match:
                findings.append(
                    f"{source_name}:{line_no}: forbidden {label} ({match.group(0)!r})"
                )
    return findings


def run_self_test() -> int:
    bad_samples = [
        "const title = 'Módulo T-00B — Administração';",
        "<Badge>PAUSED_ON_EDIT</Badge>",
        "return 'Aguardando aprovação PENDING_EDITORIAL';",
        "msg = 'Erro no agente AG-02 ao rodar QA-03'",
        "label = 'Visível para CLIENTE_PORTAL'",
        "hint = 'Requer aal2 e brand_profile_id válido'",
        "note = 'Veja audit_logs e snapshot_hash'",
        "const s = 'DRAFT';",
    ]
    for sample in bad_samples:
        if not scan_text(sample, "self-test"):
            print(f"[FAIL] self-test missed forbidden sample: {sample}", file=sys.stderr)
            return 1

    good_samples = [
        "const title = 'Administração da Plataforma';",
        "<Badge>Agendamento Pausado por Edição</Badge>",
        "return 'Aguardando Revisão Editorial';",
        "msg = 'Verificação Automática de Qualidade concluída.'",
        "label = 'Visível no Portal do Cliente'",
        "hint = 'Requer verificação em duas etapas ativa para a marca ativa.'",
        "const key = 'PENDING_FINAL'; // ux-writing-ignore-line",
    ]
    for sample in good_samples:
        hits = scan_text(sample, "self-test")
        if hits:
            print(f"[FAIL] self-test falsely flagged clean sample: {hits}", file=sys.stderr)
            return 1

    print("[OK] check_ux_writing.py self-test passed.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="GADAP Studio UX Writing gate")
    parser.add_argument("--self-test", action="store_true", help="Run built-in tests")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    files_scanned = 0
    findings: list[str] = []

    for target_dir in TARGET_DIRS:
        if not target_dir.exists():
            continue
        for path in sorted(target_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SCAN_EXTENSIONS:
                continue
            files_scanned += 1
            rel = path.relative_to(ROOT).as_posix()
            content = path.read_text(encoding="utf-8", errors="ignore")
            findings.extend(scan_text(content, rel))

    if findings:
        print("[FAIL] UX Writing violations found:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"[OK] check_ux_writing.py passed ({files_scanned} user-facing files scanned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
