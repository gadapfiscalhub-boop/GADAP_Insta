# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Última entrega:** **Fase 5 — Worker Python + Motor de Vídeo Programático (Reels 9:16), Schema/RPCs `app_worker.*` (`FOR UPDATE SKIP LOCKED`), Cloudflare R2, Calendário de Publicações (`/calendario`), Meta Graph API + Fallback `.ZIP` em 30 min e Alertas Proativos de Saúde**.
- **Banco Supabase ao vivo (`PostgreSQL 17.12`):** **10/10 migrações aplicadas** e registradas em `supabase_migrations.schema_migrations`, **`27/27` tabelas `public.*` com `ENABLE + FORCE ROW LEVEL SECURITY`**, **`24` funções `SECURITY DEFINER` auditadas** (17 em `app_private.*` + 7 em `app_worker.*`).
- **Fases concluídas:**
  - Fase 0 — Bootstrap, governança P-01 e workflows P-03 (`e09428f`, em `origin/main`).
  - Fase 1 — Migrações Supabase `0001`–`0008` (`27/27` RLS, `6/6` live tests).
  - Fase 2 — Acesso, MFA `aal2`, troca limpa de marca, Administração da Plataforma e Central de E-mail (`f7eec50`).
  - Fase 3 — Clientes & Marcas, LGPD, Budget Cap atômico, APIs públicas, R2 SigV4, offboarding limpo (`c9f3a23`).
  - Extras: chaves modernas Supabase `publishable`/`secret`/`JWKS ES256` (`33a8401`) e Cloudflare CLI `cf v1.2.0` (`a3a2447`).
  - Marco 3.5 + Fase 4 — `PostgresPlatformRepository`, `brand_style_sheets` (`0009`), Estúdio & Séries (`b0a71cd`).
  - **Fase 5** — concluída e validada localmente + ao vivo no Supabase (commit local desta entrega, sem `git push`).

## Principais Entregas — Fase 5

### Banco de Dados (Supabase ao Vivo)
- `supabase/migrations/20261221071500_worker_least_privilege_rpcs.sql` — schema `app_worker`, role opcional `gadap_worker` (`NOLOGIN`) e 7 RPCs `SECURITY DEFINER` (`SET search_path = ''`, `REVOKE ALL ... FROM PUBLIC, anon`): `claim_next_render_job`, `check_render_job_valid`, `complete_render_job`, `fail_or_cancel_render_job`, `upsert_worker_heartbeat`, `claim_due_publications`, `finalize_publication` — fila atômica com `FOR UPDATE SKIP LOCKED`, zero acesso a `invite_tokens`, `billing_*` ou `user_profiles`.

### `apps/worker` (Python Worker + Motor de Vídeo Programático)
- Venv isolado `apps/worker/.venv` (`pyproject.toml`, `requirements.txt`, `requirements-media.txt`) e script pré-flight `apps/worker/scripts/health_check.py` (`--diagnostic --json`, `--strict`, `--record-heartbeat`).
- `app/storage.py` (`BrandStorageSandbox`): isolamento `{STUDIO_STORAGE_ROOT}/{brand_id}/{raw_media,style_references,style_sheets,temp_work,exports}`, validação anti-path traversal, cota por marca, limpeza em `finally:` e limpeza de `temp_work/` órfãos no boot.
- `app/media_validator.py`: validação real pré-fila (*magic bytes*/MIME, tamanho, SHA-256, `ffprobe` com `shell=False` e timeout).
- `app/subtitles.py`: geração `.srt`/`.ass` com sanitização contra injeção de tags `{...}`.
- `app/adapters/`: `tts.py` (`edge-tts` PT-BR + `FallbackTtsAdapter`), `transcriber.py` (`faster-whisper` + `ProportionalScriptAligner`), `frame_composer.py` (`PillowFrameComposer` + guard SSRF `validate_composer_url_safe`), `ffmpeg_muxer.py` (`shell=False`, caminho `.ass` sanitizado, `terminate()` real e timeout).
- `app/r2_client.py`, `app/fallback_zip.py` (manifesto público whitelist sem prompts/style sheets/custos/logs), `app/meta_publisher.py` (bloqueado fora de `production`), `app/db_queue.py` (`PostgresWorkerQueue` + `InMemoryWorkerQueue`), `app/pipeline.py` (checkpoints de job zumbi e trava LGPD entre todas as etapas), `app/publisher_worker.py` (fallback `.ZIP` após 30 min) e `app/health_watchdog.py`.
- `app/user_messages/catalog.py` incluído em `TARGET_DIRS` de `scripts/check_ux_writing.py`.

### `apps/api`, `packages/shared` & `apps/web`
- `apps/api/app/modules/calendar/{rules,schemas,router}.py`: agendamento `UTC` + conversão IANA, intervalo mínimo de **3h no feed** (`STORY` isento), janela de silêncio **22:00–07:00**, aviso de feriados nacionais, virada de dia local, bloqueio Meta fora de `production` (protegido por `require_aal2`), fallback `.ZIP` em 30 min e endpoint `/health-alerts`.
- `apps/api/app/modules/studio/router.py`: novo endpoint `POST /api/v1/studio/render-jobs/{job_id}/cancel`.
- `apps/api/app/core/postgres_repository.py` & `repository.py`: suporte a agendamentos, mídia, cancelamento de render e heartbeats.
- `packages/shared/src/ux_copy/glossary.ts` (`CALENDAR_COPY`) & `packages/shared/src/contracts/calendar.ts`.
- `apps/web/src/app/calendario/page.tsx`, `AppShell.tsx`, `middleware.ts` e `apps/web/src/__tests__/calendar.test.ts`.

## Resultados dos Quality Gates (Fase 5)

| Gate | Resultado |
|---|---|
| `apps/worker` `ruff check` | `[OK]` All checks passed |
| `apps/worker` `mypy app` | `[OK]` Success: no issues found in 19 source files |
| `apps/worker` `pytest tests -v` | `[OK]` 12 passed (incl. `test_postgres_worker_rpcs_live.py` ao vivo no Supabase) |
| `apps/api` `ruff check` | `[OK]` All checks passed |
| `apps/api` `mypy app` | `[OK]` Success: no issues found in 50 source files |
| `apps/api` `pytest tests -v` | `[OK]` 36 passed (incl. `test_calendar_and_health.py` + `test_postgres_repo_live.py`) |
| `pytest supabase/tests/test_rls_live.py -v` | `[OK]` 6 passed (rollback automático) |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 10 migrations, 27 tables ENABLE+FORCE RLS, 24 SECURITY DEFINER |
| `pnpm typecheck` | `[OK]` `@gadap/shared` e `@gadap/web` sem erros |
| `pnpm lint` | `[OK]` No ESLint warnings or errors |
| `pnpm test` | `[OK]` Vitest `9 passed` (4 suítes) |
| `pnpm build` | `[OK]` Next.js production build |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed (168 files scanned) |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed (33 user-facing files scanned) |

## Pendências Conhecidas

1. **Confirmar `git push`** para sincronizar `origin/main` (as 10 migrações já estão aplicadas e registradas em `schema_migrations`).
2. **Stack nativa de mídia no host/container de produção:** `health_check.py --diagnostic --json` reportou `status: DEGRADED` no host Windows Python 3.14 (`ffmpeg`, `ffprobe`, `edge_tts`, `faster_whisper`, `pillow`, `playwright` ausentes; `storage` gravável em `C:\GADAP Insta\tmp\studio`). Para produção, usar container Python 3.12 com `ffmpeg`/`ffprobe` e `requirements-media.txt`.
3. **Autenticar Cloudflare CLI** (`pnpm run cf -- auth login`) e preencher credenciais externas opcionais (`R2_*`, `META_*`, OAuth Drive/OneDrive, e-mail real).

## Próximo Passo Recomendado

Iniciar a **Fase 6 — Faturamento & Extratos (`T-07`), Portal do Cliente (RPCs mascaradas + testes de ausência de chaves proibidas), Central de Avisos (Sininho), Ajuda Contextual (`?`), Paleta de Comandos (`Ctrl+K`) e acabamento final P-04**.
