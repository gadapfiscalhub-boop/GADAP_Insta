# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Última entrega:** **Cloudflare R2 `gadap-studio-media` provisionado e validado ao vivo (`PUT`/`GET`/`DELETE` SigV4 + regra de limpeza de uploads incompletos em 1 dia)** + empacotamento Python 3.12 + FFmpeg do `apps/worker` (`c2a4b5d`), sobre o MVP Completo (Fases 0 a 6, `094fa05`).
- **Cloudflare R2 ao vivo:** conta `gadap.fiscal.hub@gmail.com` autenticada via `cf` CLI, bucket `gadap-studio-media` (`ENAM`, `Standard`), token S3 restrito por bucket gravado apenas no `.env` local (gitignored, sem eco de segredos) e smoke test real `PUT`/`GET`/`DELETE` aprovado (`sha_match=True`).
- **Banco Supabase ao vivo (`PostgreSQL 17.12`):** **10/10 migrações aplicadas** e registradas em `supabase_migrations.schema_migrations`, **`27/27` tabelas `public.*` com `ENABLE + FORCE ROW LEVEL SECURITY`**, **`24` funções `SECURITY DEFINER` auditadas** (17 em `app_private.*` + 7 em `app_worker.*`) e **4 RPCs mascaradas do Portal do Cliente** testadas ao vivo sob `SET LOCAL ROLE authenticated`.
- **Fases concluídas (MVP Completo):**
  - Fase 0 — Bootstrap, governança P-01 e workflows P-03 (`e09428f`, em `origin/main`).
  - Fase 1 — Migrações Supabase `0001`–`0008` (`27/27` RLS, `6/6` live tests).
  - Fase 2 — Acesso, MFA `aal2`, troca limpa de marca, Administração da Plataforma e Central de E-mail (`f7eec50`).
  - Fase 3 — Clientes & Marcas, LGPD, Budget Cap atômico, APIs públicas, R2 SigV4, offboarding limpo (`c9f3a23`).
  - Extras: chaves modernas Supabase `publishable`/`secret`/`JWKS ES256` (`33a8401`) e Cloudflare CLI `cf v1.2.0` (`a3a2447`).
  - Marco 3.5 + Fase 4 — `PostgresPlatformRepository`, `brand_style_sheets` (`0009`), Estúdio & Séries (`b0a71cd`).
  - Fase 5 — Worker Python + Motor de Vídeo Programático (Reels 9:16), `app_worker.*` (`0010`), Calendário (`/calendario`), Meta + Fallback `.ZIP` 30 min (`0259bf4`).
  - **Fase 6** — concluída e validada localmente + ao vivo no Supabase (commit local desta entrega, sem `git push`).

## Principais Entregas — Fase 6

### `apps/api` (FastAPI)
- `apps/api/app/core/repository.py` & `postgres_repository.py`: fechamento em dois momentos (`ESTIMATED -> CONSOLIDATED`), anti-duplicidade, imutabilidade pós-consolidação (Regra #5), métodos mascarados espelhando e invocando as 4 RPCs `SECURITY DEFINER` (`get_client_portal_billing_periods`, `get_client_portal_billing_items`, `get_client_portal_content_items`, `get_client_portal_notifications`) e leitura/marcação de avisos do sininho.
- `apps/api/app/modules/billing/{__init__,schemas,service,router}.py`: cálculo no fuso IANA da marca (Regra #7), resolução de tabela de preços vigente, agrupamento por série, snapshots congelados e bloqueio duplo (`require_aal2` + `FINANCEIRO`/`ADMIN_MASTER`/`SUPER_ADMIN`).
- `apps/api/app/modules/client_portal/{__init__,schemas,router}.py`: endpoints `/api/v1/portal/*` exclusivamente com DTOs *whitelist* (zero exposição de custos internos, tokens, margem, prompts, style sheets, logs ou snapshots).
- `apps/api/app/modules/workspace/{__init__,router}.py`: Central de Avisos escopada por marca (`client_visible=false` invisível ao cliente) e busca `Ctrl+K` filtrada por papel, `aal2` e marca ativa.
- `apps/api/tests/test_route_aal2_introspection.py`: introspecção CI estendida para cobrir todas as rotas `/api/v1/billing/*`.
- Novos testes: `test_billing_portal_and_workspace.py` (varredura recursiva anti-vazamento em todos os payloads do Portal) e `test_postgres_portal_rpcs_live.py` (4 RPCs mascaradas testadas ao vivo no Supabase sob `SET LOCAL ROLE authenticated` com rollback).

### `packages/shared` & `apps/web`
- `packages/shared/src/ux_copy/glossary.ts` (`BILLING_COPY`, `CLIENT_PORTAL_COPY`, `NOTIFICATIONS_COPY`, `HELP_COPY`, `COMMAND_PALETTE_COPY`) & `packages/shared/src/contracts/billing.ts` (`formatBrlFromCents`, `filterCommandsForUser`, `getContextualHelpForPath`).
- Novos componentes transversais integrados ao `AppShell.tsx`: `NotificationBell.tsx`, `ContextualHelpDrawer.tsx` (`?` com checklist, glossário e tour guiado em 4 passos) e `CommandPalette.tsx` (`Ctrl+K` filtrado por permissão, verificação em duas etapas e marca ativa).
- Novas rotas protegidas: `/faturamento` (exige verificação em duas etapas no `middleware.ts`) e `/portal` (extrato mascarado, conteúdos e comunicados).
- Testes Vitest: `apps/web/src/__tests__/billing-portal-ux.test.ts`.

## Resultados dos Quality Gates (Fase 6 — Fechamento P-04)

| Gate | Resultado |
|---|---|
| `apps/api` `ruff check` | `[OK]` All checks passed |
| `apps/api` `mypy app` | `[OK]` Success: no issues found in 59 source files |
| `apps/api` `pytest tests -v` | `[OK]` 39 passed (incl. `test_postgres_portal_rpcs_live.py` + `test_postgres_repo_live.py` ao vivo) |
| `apps/worker` `ruff check` | `[OK]` All checks passed |
| `apps/worker` `mypy app` | `[OK]` Success: no issues found in 19 source files |
| `apps/worker` `pytest tests -v` | `[OK]` 12 passed (incl. `test_postgres_worker_rpcs_live.py` ao vivo) |
| `pytest supabase/tests/test_rls_live.py -v` | `[OK]` 6 passed (rollback automático) |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 10 migrations, 27 tables ENABLE+FORCE RLS, 24 SECURITY DEFINER |
| `pnpm typecheck` | `[OK]` `@gadap/shared` e `@gadap/web` sem erros |
| `pnpm lint` | `[OK]` No ESLint warnings or errors |
| `pnpm test` | `[OK]` Vitest `12 passed` (5 suítes) |
| `pnpm build` | `[OK]` Next.js production build (15 rotas) |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed (186 files scanned) |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed (39 user-facing files scanned) |

## Pendências Operacionais (Ações Manuais do Usuário)

1. **Conectar provedores externos opcionais:** preencher `META_*` (Instagram em produção), driver de e-mail real (`Zoho`/`Outlook Graph`/`API transacional`) e OAuth Drive/OneDrive quando desejar ativar em `staging`/`production`.
2. **Publicar imagem do worker em produção:** fazer build de `apps/worker/Dockerfile` (`python:3.12-slim` + `ffmpeg` + `requirements-media.txt`) no ambiente de destino (`APP_ENV=staging` → `production`).
3. **Rotação futura de segredos Supabase (recomendada antes de produção):** quando for promover para produção, rotacionar senha do PostgreSQL e secret key no painel Supabase.

## Próximo Passo Recomendado

Com Supabase (`10/10` migrações, `27/27` RLS), Cloudflare R2 (`gadap-studio-media` testado ao vivo) e `origin/main` sincronizados, o próximo passo é configurar os provedores externos (`e-mail`, `Meta`) e subir o ambiente `APP_ENV=staging` com o container `apps/worker/Dockerfile`.
