# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Última entrega:** **Marco 3.5 (`PostgresPlatformRepository` com RLS JWT real) + Fase 4 (`Estúdio de Produção & Revisão`, `brand_style_sheets` / `style_sheet.json`, Preview `540×960`, Agentes/QA internos, Aprovação Dupla + `strict_four_eyes` e `Séries & Temporadas`)**.
- **Banco Supabase ao vivo (`PostgreSQL 17.12`):** **9/9 migrações aplicadas** e registradas em `supabase_migrations.schema_migrations`, **`27/27` tabelas `public.*` com `ENABLE + FORCE ROW LEVEL SECURITY`**, `17` funções `SECURITY DEFINER` auditadas.
- **Fases concluídas:**
  - Fase 0 — Bootstrap, governança P-01 e workflows P-03 (`e09428f`, em `origin/main`).
  - Fase 1 — Migrações Supabase `0001`–`0008` + `0009` (`27/27` RLS, `6/6` live tests).
  - Fase 2 — Acesso, MFA `aal2`, troca limpa de marca, Administração da Plataforma e Central de E-mail (`f7eec50`).
  - Fase 3 — Clientes & Marcas, LGPD, Budget Cap atômico, APIs públicas, R2 SigV4, offboarding limpo (`c9f3a23`).
  - Extras: chaves modernas Supabase `publishable`/`secret`/`JWKS ES256` (`33a8401`) e Cloudflare CLI `cf v1.2.0` (`a3a2447`).
  - **Marco 3.5 + Fase 4** — concluídos e validados localmente + ao vivo no Supabase (commit local desta entrega, sem `git push`).

## Principais Entregas — Marco 3.5 + Fase 4

### Banco de Dados (Supabase ao Vivo)
- `supabase/migrations/20261221063500_brand_style_sheets_and_snapshot_guard.sql` — tabela interna `public.brand_style_sheets` (`ENABLE + FORCE RLS`, `anon` e `CLIENTE_PORTAL` bloqueados), colunas `style_sheet_id` / `style_sheet_hash` em `public.content_items` e trigger `app_private.enforce_content_governance()` estendido para invalidar `snapshot_hash` e pausar/cancelar jobs quando o estilo mudar pós-aprovação (Risco P-03 #14).

### `apps/api` (FastAPI)
- `apps/api/app/core/db.py` & `apps/api/app/core/postgres_repository.py` — `ContextVar` `current_rls_claims`, `rls_cursor` e `PostgresPlatformRepository` propagando claims JWT reais sob `SET LOCAL ROLE authenticated` (sem bypass `service_role`) + middleware de reset por request em `main.py` (Risco P-03 #13).
- `apps/api/app/core/repository.py` — `OptimisticConflictError` + coleções e invariantes da Fase 4 (invalidação pós-edição e de `style_sheet_hash`, cascata `PAUSED_ON_EDIT` / `CANCELLED`).
- `apps/api/app/core/user_messages/catalog.py` — mensagens PT-BR executivas para conflito `409`, `strict_four_eyes`, LGPD e continuidade de episódios.
- `apps/api/app/modules/studio/{style_sheet,schemas,agents,router}.py` — esquema `style_sheet.json` (Pydantic v2 + hash SHA-256), CRUD multi-formato com `409 Conflict`, aprovação dupla + `strict_four_eyes`, preview econômico `ECONOMY_540X960`, render final `FINAL_PAID` (travado antes da Aprovação 1 + trava LGPD + Budget Cap atômico) e agentes/QA internos (`AG-01`..`AG-04`, `QA-02`, `QA-03`).
- `apps/api/app/modules/series/{schemas,router}.py` — temporadas, bíblia, referências visuais ancoradas, episódios com `recap`/`cliffhanger`, alerta controlado no episódio seguinte (`client_visible = false`) e ordem encadeada.
- Testes: `test_postgres_repo_live.py` (ao vivo no Supabase com rollback), `test_studio_workflow_and_agents.py` e `test_series_and_seasons.py`.

### `packages/shared` & `apps/web`
- `packages/shared/src/ux_copy/glossary.ts` & `packages/shared/src/contracts/studio.ts` — copy executivo PT-BR (`STUDIO_COPY`, `SERIES_COPY`) e adaptadores wire → UI sem vazar códigos internos.
- `apps/web/src/app/estudio/page.tsx` — Estúdio multi-formato com rascunho local isolado (`draft:{userId}:{brandId}:{itemId}`), folha de estilo, prévia econômica `540×960`, render final `1080×1920`, QA e aprovação dupla.
- `apps/web/src/app/series/page.tsx` — Séries & Temporadas com ordem encadeada e alerta controlado de continuidade.
- `apps/web/src/components/layout/AppShell.tsx` e `apps/web/src/middleware.ts` — navegação e proteção para `/estudio` e `/series`.
- `apps/web/src/__tests__/studio-series.test.ts` — testes Vitest dos contratos de Estúdio e Séries.

## Resultados dos Quality Gates (Marco 3.5 + Fase 4)

| Gate | Resultado |
|---|---|
| `ruff check --config apps/api/pyproject.toml apps/api` | `[OK]` All checks passed |
| `mypy --config-file apps/api/pyproject.toml apps/api/app` | `[OK]` Success: no issues found in 46 source files |
| `pytest -c apps/api/pyproject.toml apps/api/tests -v` | `[OK]` 34 passed (incl. `test_postgres_repo_live.py` ao vivo no Supabase) |
| `pytest supabase/tests/test_rls_live.py -v` | `[OK]` 6 passed (rollback automático) |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 9 migrations, 27 tables ENABLE+FORCE RLS, 17 SECURITY DEFINER |
| `pnpm typecheck` | `[OK]` `@gadap/shared` e `@gadap/web` sem erros |
| `pnpm lint` | `[OK]` No ESLint warnings or errors |
| `pnpm test` | `[OK]` Vitest `6 passed` (3 suítes) |
| `pnpm build` | `[OK]` Next.js 15.2.8 build de produção (12 rotas) |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed (130 files scanned) |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed (29 user-facing files scanned) |

## Pendências Conhecidas

1. **Confirmar `git push`** para sincronizar `origin/main` (as 9 migrações já estão aplicadas e registradas em `schema_migrations`).
2. **Dependências de mídia do host para Fase 5:** `ffmpeg`, `ffprobe`, `edge-tts`, `faster-whisper`, `Pillow`/`av` (avaliar venv Python 3.12 para `apps/worker` caso `ctranslate2`/`av` não tenham wheel `cp314` Windows).
3. **Autenticar Cloudflare CLI** (`pnpm run cf -- auth login`) e preencher credenciais externas opcionais (`R2_*`, `META_*`, OAuth Drive/OneDrive, e-mail real).

## Próximo Passo Recomendado

Iniciar a **Fase 5 — Worker Python + Motor de Vídeo Programático (Reels: `edge-tts`, `faster-whisper`, Frame Composer, `ffmpeg` com `shell=False` e `health_check.py`), isolamento `/storage/studio/{brand_id}/`, role mínima `gadap_worker` / RPCs `FOR UPDATE SKIP LOCKED`, Calendário de Publicações (`UTC` + 3h + janela de silêncio + feriados) e Meta Graph API + Fallback `.ZIP` em 30 min**.
