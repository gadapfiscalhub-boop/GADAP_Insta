# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Fase concluída:** **Fase 2 — Acesso, MFA `aal2`, Troca Limpa de Marca, Administração da Plataforma e Central de E-mail (`EmailTransportAdapter`)**
- **Fases anteriores:**
  - Fase 0 — Bootstrap do repositório, governança permanente (P-01) e workflows (P-03) (`e09428f`, já publicada em `origin/main`).
  - Fase 1 — Migrações Supabase, RLS, `aal2`, `audit_logs` imutável e RPCs mascaradas do Portal do Cliente (`e99d5e1`, commit local pendente de `git push`).
- **Branch / Remoto:** `main` → `https://gadapfiscalhub-boop/GADAP_Insta.git` (app **Supabase for GitHub** conectado exclusivamente a este repositório).
- **Commit da Fase 2:** local apenas (nenhum `git push` executado — revisar antes de enviar, pois o push aciona as migrações da Fase 1 no Supabase for GitHub).

## Arquivos Criados / Alterados na Fase 2

### Workspace & Governança
- `.env.example` — adicionadas variáveis públicas do Next.js (`NEXT_PUBLIC_APP_ENV`, `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, nunca `SERVICE_ROLE_KEY`).
- `package.json` — adicionado script `"test": "pnpm -r --if-present test"`.
- `pnpm-lock.yaml` — lockfile do workspace (`@gadap/shared`, `@gadap/web`).
- `scripts/check_secrets.py` — otimização de desempenho usando `os.walk` com poda de `SKIP_DIRS` (`node_modules`, `.venv`, `.next`).

### `packages/shared` (`@gadap/shared`)
- `packages/shared/package.json`, `packages/shared/tsconfig.json`, `packages/shared/src/index.ts`
- `packages/shared/src/ux_copy/glossary.ts` — dicionário executivo PT-BR alinhado a `docs/ux-glossary.md` (zero códigos internos ou enums crus).
- `packages/shared/src/contracts/roles.ts` — tipos e mapeadores de papéis, status editoriais, formatos e faturamento.
- `packages/shared/src/contracts/auth.ts` — constantes `X-Brand-Profile-Id`, `gadap-brand-context`, `draft:{userId}:{brandId}:{itemId}` e utilitários de purga.
- `packages/shared/src/contracts/api.ts` — interfaces camelCase e adaptadores wire → UI para sessão, marcas, empresas, convites, Central de E-mail e histórico de auditoria.

### `apps/api` (FastAPI — venv isolado em `apps/api/.venv`, Python 3.14.4)
- `apps/api/pyproject.toml`, `apps/api/requirements.txt`
- `apps/api/app/core/config.py` — `Settings` (`APP_ENV`, Supabase, `EmailTransportAdapter`, CORS).
- `apps/api/app/core/user_messages/catalog.py` — catálogo executivo PT-BR auditado pelo gate de UX Writing.
- `apps/api/app/core/logging_sanitizer.py` — redação de `?token=`, fragmentos, `Bearer` e chaves sensíveis + `SafeAccessLogMiddleware`.
- `apps/api/app/core/db.py` — propagação de claims JWT reais (`sub`, `aal`) sob `SET LOCAL ROLE authenticated`.
- `apps/api/app/core/repository.py` — protocolo `PlatformRepository` + `InMemoryPlatformRepository` (append-only `audit_logs`, CNPJ alfanumérico, `token_hash` SHA-256, Kill Switch e Email Hub).
- `apps/api/app/core/security.py` — validação JWT (sem confiar em `user_metadata`), `require_aal2`, `require_super_admin`, `require_brand_context` e auditoria automática de `403`.
- `apps/api/app/modules/auth/{schemas,service,router}.py` — `/me`, `/mfa/enrolled`, `/brand-switch`, convites sem senha (`extra="forbid"`, hash SHA-256, TTL 24h convite / 30 min redefinição, link via `#token=`), aceite e revogação.
- `apps/api/app/modules/brands/router.py` — validação estrita `X-Brand-Profile-Id` vs recurso alvo.
- `apps/api/app/modules/platform_admin/{schemas,session_revoker,router}.py` — empresas (CNPJ alfanumérico), marcas, gestão de Super Admins (proteção do último ativo), Kill Switch (`USER | BRAND | GLOBAL`) e auditoria read-only.
- `apps/api/app/modules/email_hub/{transport,service,router}.py` e `templates/catalog.py` — `EmailTransportAdapter` (`smtp_tls`, `microsoft_graph_oauth2`, `api_transactional`, `memory`), segregação `INTERNAL` vs `CLIENT_PORTAL`, idempotência, supressão e redirecionamento obrigatório de 100% fora de `production`.
- `apps/api/app/main.py` — factory `create_app()` com injeção de dependências.
- `apps/api/tests/` — 6 suítes (`conftest.py`, `test_route_aal2_introspection.py`, `test_auth_mfa_and_invites.py`, `test_brand_isolation.py`, `test_platform_admin_and_kill_switch.py`, `test_email_hub.py`, `test_rls_propagation.py`).

### `apps/web` (Next.js 15 App Router, TypeScript strict, Tailwind v4)
- `apps/web/package.json`, `next.config.ts`, `tsconfig.json`, `postcss.config.mjs`, `eslint.config.mjs`, `vitest.config.ts`, `src/app/globals.css`.
- `apps/web/src/lib/supabase/{client,server}.ts` e `src/middleware.ts` — SSR com `cache: 'no-store'` e bloqueio/redirecionamento para `/acesso/configurar-mfa`.
- `apps/web/src/lib/brand/{request-controller,brand-store,api-client,switch-brand}.ts` — `switchBrand()` com `AbortController`, limpeza de TanStack Query + Zustand, `BroadcastChannel('gadap-brand-context')`, `router.refresh()` e purga de rascunhos `draft:{userId}:*` no logout.
- `apps/web/src/components/{providers/AppProviders,layout/EnvironmentBanner,layout/BrandSwitcher,layout/AppShell}.tsx`.
- `apps/web/src/app/{layout,page}.tsx` e rotas `/acesso`, `/acesso/convite`, `/acesso/configurar-mfa`, `/selecionar-marca` e `/administracao` (com `<dialog>` nativo de confirmação para Kill Switch).
- `apps/web/src/__tests__/switch-brand.test.ts` — testes Vitest de troca limpa de marca e isolamento/purga de rascunhos.

## Resultados dos Quality Gates (Fase 2)

| Gate | Resultado |
|---|---|
| `ruff check --config apps/api/pyproject.toml apps/api` | `[OK]` All checks passed |
| `mypy --config-file apps/api/pyproject.toml apps/api/app` | `[OK]` Success: no issues found in 27 source files |
| `pytest -c apps/api/pyproject.toml apps/api/tests -v` | `[OK]` 21 passed (incl. introspecção recursiva FastAPI 0.168 `>= 18` rotas sensíveis com `require_aal2`) |
| Smoke check `app.main:app` | `[OK]` `API loaded: GADAP Studio API 8` |
| `pnpm typecheck` | `[OK]` `@gadap/shared` e `@gadap/web` sem erros |
| `pnpm lint` | `[OK]` No ESLint warnings or errors |
| `pnpm test` | `[OK]` Vitest `2 passed` (`switch-brand.test.ts`) |
| `pnpm build` | `[OK]` Next.js 15.2.8 build de produção (9 rotas) |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed (93 files scanned) |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed (24 user-facing files scanned) |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 7 migrações, 26 tabelas com `ENABLE + FORCE RLS`, 16 funções `SECURITY DEFINER` auditadas |

## Pendências Conhecidas

1. **Revisar e autorizar `git push`** — há 2 commits locais à frente de `origin/main` (Fase 1 e Fase 2). Enviar para `main` acionará as migrações da Fase 1 no Supabase for GitHub.
2. **Configurar `.env` local** (copiando `.env.example`) com `SUPABASE_*`, `DATABASE_URL`, `SUPER_ADMIN_TEST_EMAIL` e credenciais de e-mail (`smtp_tls`, `microsoft_graph_oauth2` ou `api_transactional`), e rodar `python -m pytest supabase/tests/test_rls_live.py -v`.
3. **FFmpeg / ffprobe** — instalar no host antes da **Fase 5**.
4. **Adapter PostgreSQL do `PlatformRepository`** — plugar `PostgresPlatformRepository` usando `rls_transaction` em `apps/api/app/core/db.py` assim que `DATABASE_URL` estiver disponível em ambiente real.

## Próximo Passo Recomendado

1. Confirmar **`git push`** (Fases 1 e 2) ou validar localmente com `.env` preenchido (`test_rls_live.py`).
2. Aprovar o início da **Fase 3 — Clientes & Marcas, LGPD, APIs Públicas Gratuitas (BrasilAPI, OpenCEP/ViaCEP, IBGE), upload pré-assinado R2 e offboarding limpo**.
