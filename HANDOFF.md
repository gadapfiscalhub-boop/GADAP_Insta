# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Fase concluída:** **Fase 1 — Migrações Supabase, RLS, `aal2`, `audit_logs` Imutável e RPCs Mascaradas do Portal do Cliente + Suíte de Testes**
- **Fase anterior:** Fase 0 — Bootstrap do repositório, governança permanente (P-01) e workflows (P-03) (`e09428f`, já publicada em `origin/main`).
- **Branch / Remoto:** `main` → `https://gadapfiscalhub-boop/GADAP_Insta.git` (app **Supabase for GitHub** conectado exclusivamente a este repositório).
- **Commit da Fase 1:** local apenas (nenhum `git push` executado ainda — revisar antes de enviar, pois o push aciona as migrações no Supabase for GitHub).

## Arquivos Criados / Alterados na Fase 1

- `supabase/config.toml` — configuração do projeto Supabase (`major_version = 15`, MFA TOTP habilitado, signup aberto e anônimos desativados).
- `supabase/migrations/20261219170001_core_auth_rbac_brands.sql` — schema `app_private`, enums, `organizations` (CNPJ alfanumérico), `brand_profiles`, `user_profiles`, `brand_memberships` e `invite_tokens` (apenas `token_hash` SHA-256, zero senhas).
- `supabase/migrations/20261219170002_audit_logs_immutable.sql` — `audit_logs` append-only com trigger bloqueando `UPDATE`/`DELETE` e `REVOKE UPDATE, DELETE, TRUNCATE`.
- `supabase/migrations/20261219170003_content_series_approvals.sql` — `seasons`, `episodes`, `content_items` (máquina de estados, `version` otimista, `snapshot_hash`, aprovação dupla, `strict_four_eyes`, invalidação pós-edição) e `agent_runs` (estritamente interno).
- `supabase/migrations/20261219170004_jobs_calendar_media_lgpd.sql` — `media_assets`, `render_jobs` (trava `540×960` antes da Aprovação 1 + proteção job zumbi), `publication_schedules`, `lgpd_consents`, `brand_integrations` (Drive/OneDrive somente leitura), `brand_monthly_usage`, funções de fuso `UTC → local`, cascata `PAUSED_ON_EDIT`/`CANCELLED` e RPC atômica `consume_brand_budget_cap` (`SELECT ... FOR UPDATE`).
- `supabase/migrations/20261219170005_billing_snapshots_client_rpcs.sql` — `brand_pricing_rules`, `billing_periods`, `billing_items` (anti-duplicidade `UNIQUE`, snapshot congelado e imutabilidade em `CONSOLIDATED`) e RPCs mascaradas `get_client_portal_billing_periods`, `get_client_portal_billing_items` e `get_client_portal_content_items`.
- `supabase/migrations/20261219170006_email_hub_notifications_health.sql` — `email_domains`, `email_templates` (segregados por audiência), `email_queue` (idempotente), `email_suppressions`, `notifications` (`client_visible` default `false`), `external_api_cache`, `health_heartbeats` e RPC mascarada `get_client_portal_notifications`.
- `supabase/migrations/20261219170007_rls_policies_and_aal2.sql` — helpers em `app_private`, `REVOKE ALL ... FROM anon`, `ENABLE + FORCE ROW LEVEL SECURITY` em todas as 26 tabelas `public.*` e políticas `TO authenticated` com barreira dupla MFA `aal2` e isolamento estrito por marca.
- `supabase/tests/test_migrations_static.py` — validador estático offline (stdlib Python).
- `supabase/tests/test_rls_live.py` — suíte pytest + psycopg pronta para rodar ao configurar `DATABASE_URL` no `.env`.
- `supabase/tests/requirements.txt` & `supabase/tests/README.md`.
- `package.json` — adicionado script `test:supabase:static`.
- `HANDOFF.md` — atualizado com resultados da Fase 1.

## Resultados dos Quality Gates (Fase 1)

| Gate | Resultado |
|---|---|
| `python supabase/tests/test_migrations_static.py` | `[OK]` 7 migrações, 26 tabelas com `ENABLE + FORCE RLS`, 16 funções `SECURITY DEFINER` auditadas |
| `python scripts/check_secrets.py --self-test` | `[OK]` self-test passed |
| `python scripts/check_secrets.py` | `[OK]` passed (23 files scanned) |
| `python scripts/check_ux_writing.py --self-test` | `[OK]` self-test passed |
| `python scripts/check_ux_writing.py` | `[OK]` passed (0 user-facing files scanned) |

## Pendências Conhecidas

1. **Revisar e autorizar `git push`** — ao enviar para `main`, o app Supabase for GitHub poderá executar as migrações em `supabase/migrations/`.
2. **Configurar `.env` local** (copiando `.env.example`) com `DATABASE_URL` e executar `python -m pytest supabase/tests/test_rls_live.py -v` contra o Supabase real.
3. **Fase 2** — iniciar scaffold de `apps/api` (FastAPI + validação JWT/propagação RLS + `require_aal2` + introspecção de rotas + convites sem senha + Administração da Plataforma + Central de E-mail com `EmailTransportAdapter`) e `apps/web` (Next.js + login/MFA onboarding + troca limpa de marca com `BroadcastChannel`).
4. **FFmpeg / ffprobe** — instalar no host antes da **Fase 5**.

## Próximo Passo Recomendado

1. Confirmar **`git push`** da Fase 1 (ou criar PR/branching no Supabase) e, após configurar `DATABASE_URL` no `.env`, rodar `python -m pytest supabase/tests/test_rls_live.py -v`.
2. Aprovar o início da **Fase 2**.
