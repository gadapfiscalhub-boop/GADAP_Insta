# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Última entrega:** **8/8 migrações aplicadas ao vivo no Supabase (`PostgreSQL 17.12`)** com `26/26` tabelas `ENABLE + FORCE RLS`, **`6/6` testes ao vivo `test_rls_live.py` aprovados**, e **Auditoria P-03 completa do Plano Mestre** ([docs/implementation_plan.md](docs/implementation_plan.md) — **16 riscos mitigados**, Marco 3.5 `PostgresPlatformRepository` e **Motor de Vídeo Programático Reels** incorporados).
- **Fases concluídas:**
  - Fase 0 — Bootstrap, governança permanente (P-01) e workflows (P-03) (`e09428f`, em `origin/main`).
  - Fase 1 — Migrações Supabase (`0001`–`0008`, RLS, `aal2`, `audit_logs` imutável, RPCs mascaradas e grants mínimos `authenticated`) — **aplicadas e validadas ao vivo no Supabase**.
  - Fase 2 — Acesso, MFA `aal2`, troca limpa de marca, Administração da Plataforma e Central de E-mail (`f7eec50`, commit local).
  - Fase 3 — Clientes & Marcas, LGPD, Budget Cap atômico, APIs públicas gratuitas, R2 SigV4 e offboarding limpo (`c9f3a23`, commit local).
  - Extras concluídos: chaves modernas Supabase `publishable`/`secret`/`JWKS ES256` (`33a8401`) e CLI oficial Cloudflare `cf v1.2.0` (`a3a2447`).
- **Branch / Remoto:** `main` → `https://gadapfiscalhub-boop/GADAP_Insta.git` (commits locais pendentes de `git push`).

## Banco Supabase ao Vivo (`PostgreSQL 17.12`)

- **Migrações registradas em `supabase_migrations.schema_migrations` (8/8):**
  - `20261219170001_core_auth_rbac_brands`
  - `20261219170002_audit_logs_immutable`
  - `20261219170003_content_series_approvals`
  - `20261219170004_jobs_calendar_media_lgpd`
  - `20261219170005_billing_snapshots_client_rpcs`
  - `20261219170006_email_hub_notifications_health`
  - `20261219170007_rls_policies_and_aal2`
  - `20261220141500_grant_authenticated_privileges` *(nova — grants explícitos `authenticated`, `anon` revogado, `audit_logs` somente `SELECT, INSERT`)*
- **Auditoria pós-aplicação:** `26/26` tabelas `public.*` com `ENABLE + FORCE ROW LEVEL SECURITY`, `17` funções `app_private`, `4` RPCs mascaradas (`get_client_portal_*`).
- **Suíte ao vivo `pytest supabase/tests/test_rls_live.py -v`:** **`6 passed`** (todos em transações com rollback — zero lixo no banco):
  - `test_cross_brand_isolation` — PASSED
  - `test_aal2_required_for_admin_and_finance` — PASSED
  - `test_audit_logs_immutable` — PASSED
  - `test_strict_four_eyes_and_invalidation_cascade` — PASSED
  - `test_billing_freeze_and_client_portal_masking` — PASSED
  - `test_timezone_rollover_utc_to_sao_paulo` — PASSED

> **Segurança:** ZERO credenciais neste arquivo. `.env` e `apps/web/.env.local` permanecem ignorados pelo Git. Recomenda-se rotacionar a senha do banco e a `SUPABASE_SECRET_KEY` no painel do Supabase após os testes iniciais.

## Atualização do Plano Mestre — Motor de Vídeo Programático (Reels)

- Adicionado a [docs/implementation_plan.md](docs/implementation_plan.md) (Fases 4 e 5 + Riscos P-03 #10–#12):
  - Pipeline gratuito/open-source: `edge-tts` → `faster-whisper` → camada programática de frames (`HyperFrames` / `Pillow` + filtros FFmpeg) → `ffmpeg` (H.264/AAC/30fps).
  - Isolamento por marca em `STUDIO_STORAGE_ROOT/{brand_id}/` (`raw_media/`, `style_references/`, `style_sheets/`, `temp_work/`, `exports/`) com limpeza em `finally:` e persistência no Cloudflare R2.
  - Esquema `style_sheet.json`, endpoint de preview econômico (`540×960`, pré-Aprovação 1) e script `apps/worker/scripts/health_check.py`.
- **Diagnóstico atual do host (Windows, Python 3.14.4):** `ffmpeg`/`ffprobe`, `edge_tts`, `faster_whisper`, `PIL`, `av`, `playwright`, `numpy` ainda **não** estão instalados no ambiente local.

## Resultados dos Quality Gates

| Gate | Resultado |
|---|---|
| `pytest supabase/tests/test_rls_live.py -v` (Supabase real) | `[OK]` 6 passed |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 8 migrations, 26 tables ENABLE+FORCE RLS, 16 SECURITY DEFINER |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed |
| `ruff` / `mypy` / `pytest` (`apps/api`, última execução em `33a8401`) | `[OK]` 37 files clean, 31 passed |
| `pnpm typecheck` / `lint` / `test` / `build` (última execução em `33a8401`) | `[OK]` 4 passed Vitest, Next.js build 10 rotas |

## Pendências Conhecidas

1. **Confirmar `git push`** para sincronizar `origin/main` com os commits locais (as migrações já foram aplicadas no Supabase e registradas em `schema_migrations`).
2. **Autenticar Cloudflare CLI** (`pnpm run cf -- auth login`) e preencher credenciais externas opcionais (`R2_*`, `META_*`, OAuth Drive/OneDrive, e-mail real).
3. **Dependências de vídeo do host** (`ffmpeg`, `ffprobe` e venv isolado para `apps/worker` — avaliar Python 3.12 caso `ctranslate2`/`av` não tenham wheel `cp314` Windows).

## Próximo Passo Recomendado

Aprovar o plano atualizado e indicar a ordem de execução desejada:
1. Seguir a sequência **Fase 4 → Fase 5** (Estúdio de Produção + `style_sheet.json` + preview `540×960` → Worker de Vídeo Programático + Calendário + Meta/Fallback `.ZIP`), **ou**
2. Fazer primeiro o bootstrap de `apps/worker` (`health_check.py`, esquema `style_sheet.json` e serviço assíncrono com adapters mockáveis).
