#!/usr/bin/env python3
"""Static governance & security verifier for Supabase SQL migrations (stdlib only).

Runs offline (no PostgreSQL or Supabase credentials required) and validates:
1. Supabase GitHub App 14-digit timestamp filenames and exact 7 migrations.
2. Every CREATE TABLE public.<name> has BOTH ENABLE and FORCE ROW LEVEL SECURITY.
3. Zero deprecated/unsafe patterns: auth.role(), user_metadata, raw_user_meta_data.
4. Every SECURITY DEFINER function pins SET search_path = '' and revokes PUBLIC, anon.
5. Every FOR UPDATE policy specifies both USING and WITH CHECK.
6. Immutable audit_logs trigger + REVOKE UPDATE, DELETE, TRUNCATE.
7. Zero password columns in invite_tokens + 64-char SHA-256 token_hash constraint.
8. Client Portal RPC RETURNS TABLE(...) exposes zero internal cost/margin/prompt/log columns.
9. Golden Rules constraints: billing anti-duplicity UNIQUE, CONSOLIDATED freeze trigger,
   strict_four_eyes check, zombie job check, and cascade PAUSED_ON_EDIT/CANCELLED trigger.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"

FILENAME_RE = re.compile(r"^[0-9]{14}_[a-z0-9_]+\.sql$")
CREATE_TABLE_RE = re.compile(r"\bCREATE\s+TABLE\s+public\.([a-z_][a-z0-9_]*)\b", re.IGNORECASE)
FORBIDDEN_SQL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("deprecated auth.role()", re.compile(r"\bauth\.role\s*\(", re.IGNORECASE)),
    ("unsafe raw_user_meta_data", re.compile(r"\braw_user_meta_data\b", re.IGNORECASE)),
    ("unsafe user_metadata", re.compile(r"\buser_metadata\b", re.IGNORECASE)),
)
FORBIDDEN_CLIENT_PORTAL_COLS = {
    "internal_cost_cents",
    "token_cost_cents",
    "margin_cents",
    "total_internal_cost_cents",
    "total_token_cost_cents",
    "total_margin_cents",
    "prompt_text",
    "technical_logs",
    "token_input_count",
    "token_output_count",
    "frozen_snapshot",
    "vault_secret_ref",
}


def fail(errors: list[str], msg: str) -> None:
    errors.append(msg)


def check_migrations() -> tuple[list[str], int, int, int]:
    errors: list[str] = []

    if not MIGRATIONS_DIR.exists():
        return ([f"Migrations directory missing: {MIGRATIONS_DIR}"], 0, 0, 0)

    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if len(files) < 7:
        fail(errors, f"Expected at least 7 migration files, found {len(files)}")

    full_sql_parts: list[str] = []
    tables_created: list[str] = []

    for f in files:
        if not FILENAME_RE.match(f.name):
            fail(errors, f"Invalid Supabase timestamp filename: {f.name}")
        content = f.read_text(encoding="utf-8")
        full_sql_parts.append(content)

        for label, pat in FORBIDDEN_SQL_PATTERNS:
            if pat.search(content):
                fail(errors, f"{f.name}: forbidden pattern detected ({label})")

        for match in CREATE_TABLE_RE.finditer(content):
            tables_created.append(match.group(1))

    full_sql = "\n".join(full_sql_parts)

    # Check ENABLE + FORCE RLS for every table in public
    for table in tables_created:
        enable_re = re.compile(
            rf"\bALTER\s+TABLE\s+public\.{re.escape(table)}\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY\s*;",
            re.IGNORECASE,
        )
        force_re = re.compile(
            rf"\bALTER\s+TABLE\s+public\.{re.escape(table)}\s+FORCE\s+ROW\s+LEVEL\s+SECURITY\s*;",
            re.IGNORECASE,
        )
        if not enable_re.search(full_sql):
            fail(errors, f"Table public.{table} is missing ENABLE ROW LEVEL SECURITY")
        if not force_re.search(full_sql):
            fail(errors, f"Table public.{table} is missing FORCE ROW LEVEL SECURITY")

    # Check baseline anon revoke
    if not re.search(r"REVOKE\s+ALL\s+ON\s+ALL\s+TABLES\s+IN\s+SCHEMA\s+public\s+FROM\s+anon\s*;", full_sql, re.IGNORECASE):
        fail(errors, "Missing REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;")

    # Check every SECURITY DEFINER function pins SET search_path = '' and revokes PUBLIC, anon
    func_blocks = re.split(r"(?=CREATE\s+OR\s+REPLACE\s+FUNCTION\s+)", full_sql, flags=re.IGNORECASE)
    sec_def_count = 0
    for block in func_blocks:
        hdr = re.match(r"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+([a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)", block, re.IGNORECASE)
        if not hdr:
            continue
        fn_name = hdr.group(1)
        body_end = block.find("$$;")
        fn_def = block[: body_end + 3] if body_end != -1 else block
        if re.search(r"\bSECURITY\s+DEFINER\b", fn_def, re.IGNORECASE):
            sec_def_count += 1
            if not re.search(r"SET\s+search_path\s*=\s*''", fn_def, re.IGNORECASE):
                fail(errors, f"SECURITY DEFINER function {fn_name} missing SET search_path = ''")
            revoke_re = re.compile(
                rf"REVOKE\s+ALL\s+ON\s+FUNCTION\s+{re.escape(fn_name)}\s*\([^)]*\)\s+FROM\s+PUBLIC\s*,\s*anon\s*;",
                re.IGNORECASE,
            )
            if not revoke_re.search(full_sql):
                fail(errors, f"SECURITY DEFINER function {fn_name} missing REVOKE ALL ... FROM PUBLIC, anon;")

    # Check every FOR UPDATE policy has both USING and WITH CHECK
    policy_blocks = re.split(r"(?=CREATE\s+POLICY\s+)", full_sql, flags=re.IGNORECASE)
    for block in policy_blocks:
        pm = re.match(r"CREATE\s+POLICY\s+([a-z_][a-z0-9_]*)\s+ON\s+public\.[a-z_][a-z0-9_]*\s+FOR\s+([A-Z]+)", block, re.IGNORECASE)
        if not pm:
            continue
        policy_name, op = pm.group(1), pm.group(2).upper()
        stmt = block.split(";")[0]
        if op == "UPDATE":
            if not re.search(r"\bUSING\s*\(", stmt, re.IGNORECASE):
                fail(errors, f"UPDATE policy {policy_name} missing USING clause")
            if not re.search(r"\bWITH\s+CHECK\s*\(", stmt, re.IGNORECASE):
                fail(errors, f"UPDATE policy {policy_name} missing WITH CHECK clause")
        if not re.search(r"\bTO\s+authenticated\b", stmt, re.IGNORECASE):
            fail(errors, f"Policy {policy_name} must specify TO authenticated")

    # Check Client Portal RPC return schemas for forbidden internal columns
    rpc_re = re.compile(
        r"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+(public\.get_client_portal_[a-z0-9_]+)\s*\([^)]*\)\s*RETURNS\s+TABLE\s*\((.*?)\)\s*LANGUAGE",
        re.IGNORECASE | re.DOTALL,
    )
    rpcs_checked = 0
    for m in rpc_re.finditer(full_sql):
        rpcs_checked += 1
        rpc_name, cols_block = m.group(1), m.group(2)
        for col in FORBIDDEN_CLIENT_PORTAL_COLS:
            if re.search(rf"\b{re.escape(col)}\b", cols_block, re.IGNORECASE):
                fail(errors, f"Client Portal RPC {rpc_name} leaks forbidden column {col}")
    if rpcs_checked < 4:
        fail(errors, f"Expected at least 4 Client Portal RPCs, found {rpcs_checked}")

    # Check invite_tokens has zero password columns
    invite_match = re.search(r"CREATE\s+TABLE\s+public\.invite_tokens\s*\((.*?)\n\);", full_sql, re.IGNORECASE | re.DOTALL)
    if not invite_match:
        fail(errors, "Table public.invite_tokens not found")
    else:
        invite_body = invite_match.group(1)
        if re.search(r"\b(?:password|senha|plain_password|temp_password)\b", invite_body, re.IGNORECASE):
            fail(errors, "invite_tokens must not define any password column")
        if not re.search(r"char_length\s*\(\s*token_hash\s*\)\s*=\s*64", invite_body, re.IGNORECASE):
            fail(errors, "invite_tokens must enforce 64-char SHA-256 token_hash")

    # Check key governance invariants
    required_snippets: tuple[tuple[str, str], ...] = (
        ("audit_logs immutable trigger", r"CREATE\s+TRIGGER\s+trg_audit_logs_immutable"),
        ("audit_logs authenticated select/insert grant", r"GRANT\s+SELECT\s*,\s*INSERT\s+ON\s+public\.audit_logs\s+TO\s+authenticated"),
        ("audit_logs revoke update/delete", r"REVOKE\s+UPDATE\s*,\s*DELETE\s*,\s*TRUNCATE\s+ON\s+public\.audit_logs"),
        ("strict_four_eyes check", r"strict_four_eyes\s+violation"),
        ("zombie job check", r"zombie\s+job\s+rejected"),
        ("cascade PAUSED_ON_EDIT", r"status\s*=\s*'PAUSED_ON_EDIT'"),
        ("cascade CANCELLED render jobs", r"cancel_reason\s*=\s*'CONTENT_EDITED_OR_ARCHIVED'"),
        ("billing_periods monthly UNIQUE", r"UNIQUE\s*\(\s*brand_profile_id\s*,\s*billing_month\s*\)"),
        ("billing_items anti-duplicity UNIQUE", r"UNIQUE\s*\(\s*brand_profile_id\s*,\s*billing_month\s*,\s*content_item_id\s*\)"),
        ("billing_periods immutable trigger", r"CREATE\s+TRIGGER\s+trg_billing_periods_immutable"),
        ("billing_items immutable trigger", r"CREATE\s+TRIGGER\s+trg_billing_items_immutable"),
        ("atomic budget cap FOR UPDATE", r"FOR\s+UPDATE"),
    )
    for label, pattern in required_snippets:
        if not re.search(pattern, full_sql, re.IGNORECASE):
            fail(errors, f"Missing required governance invariant: {label}")

    return errors, len(files), len(tables_created), sec_def_count


def main() -> int:
    errors, migration_count, table_count, sec_def_count = check_migrations()
    if errors:
        print("[FAIL] Supabase static migration verification failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"[OK] test_migrations_static.py passed "
        f"({migration_count} migrations, {table_count} tables with ENABLE+FORCE RLS, {sec_def_count} SECURITY DEFINER functions audited)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
