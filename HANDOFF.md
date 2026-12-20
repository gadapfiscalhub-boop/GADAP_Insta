# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Fase concluída:** **Fase 3 — Clientes & Marcas, LGPD, Budget Cap Atômico, APIs Públicas Gratuitas, Upload Pré-Assinado R2, Conectores Somente Leitura e Offboarding Limpo**
- **Fases anteriores:**
  - Fase 0 — Bootstrap, governança permanente (P-01) e workflows (P-03) (`e09428f`, em `origin/main`).
  - Fase 1 — Migrações Supabase, RLS, `aal2`, `audit_logs` imutável e RPCs mascaradas (`e99d5e1`, commit local pendente de `git push`).
  - Fase 2 — Acesso, MFA `aal2`, troca limpa de marca, Administração da Plataforma e Central de E-mail (`f7eec50`, commit local pendente de `git push`).
- **Branch / Remoto:** `main` → `https://gadapfiscalhub-boop/GADAP_Insta.git`.
- **Commit da Fase 3:** local apenas (nenhum `git push` executado).

## Chaves Locais Geradas (Gitignored)

| Arquivo | Variáveis Configuradas | Status |
|---|---|---|
| `.env` | `APP_ENV=development`, `SUPABASE_JWT_SECRET` (64-hex CSPRNG), `TOKEN_ENCRYPTION_KEY` (Fernet 32-byte), `EMAIL_TRANSPORT=memory`, `SUPER_ADMIN_TEST_EMAIL=admin-test@gadapstudio.local`, `EMAIL_FROM_ADDRESS=no-reply@gadapstudio.local` | Gerado localmente, ignorado pelo Git |
| `apps/web/.env.local` | `NEXT_PUBLIC_APP_ENV=development`, `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` | Gerado localmente, ignorado pelo Git |

> **Credenciais externas (só você pode fornecer nos painéis dos provedores):** `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, credenciais **Cloudflare R2** (`R2_*`), **Meta Graph API** (`META_*`), **Google Drive/OneDrive OAuth** e credenciais de e-mail real (`SMTP_*` / `MS_GRAPH_*` / `EMAIL_API_*`).

## Arquivos Criados / Alterados na Fase 3

### Workspace & Governança
- `.gitignore` — adicionado `*.tsbuildinfo` e removido `apps/web/tsconfig.tsbuildinfo` do índice Git.
- `scripts/check_secrets.py` — ignora arquivos `.env` locais **não rastreados** no scan de disco (arquivos `.env` rastreados continuam estritamente bloqueados por `check_tracked_env_files()`).

### `packages/shared` (`@gadap/shared`)
- `packages/shared/src/ux_copy/glossary.ts` — adicionado `CLIENTS_BRANDS_COPY` em PT-BR executivo.
- `packages/shared/src/contracts/clients_brands.ts` — interfaces camelCase, mappers e builders de payload wire para presets, configurações, preços, Budget Cap, LGPD, upload R2, conectores somente leitura, consultas públicas e offboarding.
- `packages/shared/src/index.ts` — reexporta `contracts/clients_brands`.

### `apps/api` (FastAPI)
- `apps/api/app/core/config.py` — adicionadas variáveis R2, `TOKEN_ENCRYPTION_KEY`, limiar de falhas e TTL de cache de APIs públicas.
- `apps/api/app/core/user_messages/catalog.py` — mensagens PT-BR para Fase 3 (zero códigos/enums crus).
- `apps/api/app/core/token_vault.py` — cofre `TokenVault` com criptografia `Fernet` (`vault://...`).
- `apps/api/app/core/repository.py` — métodos para `pricing_rules`, `brand_monthly_usage` com `consume_budget_cap_atomic` (`threading.Lock` + `ZoneInfo` `UTC -> local`), `billing_periods`, `lgpd_consents`, `anonymize_user_pii`, `brand_integrations`, `schedules`, `render_jobs`, `notifications` (`client_visible` default `false`), `external_api_cache` e `health_heartbeats`.
- `apps/api/app/modules/storage/r2_presigner.py` — URLs pré-assinadas AWS SigV4 (TTL travado 300–900s), prefixo estrito `brands/{brand_id}/` e fallback local quando R2 não está configurado.
- `apps/api/app/modules/public_apis/{service,router}.py` — BrasilAPI (CNPJ alfanumérico, feriados, bancos), OpenCEP → ViaCEP e IBGE com cache, fallback manual silencioso e alerta interno na 3ª falha consecutiva.
- `apps/api/app/modules/clients_brands/{presets,schemas,router}.py` — presets por ramo, parâmetros/`strict_four_eyes`, preços, Budget Cap atômico, LGPD (aceite, exportação, anonimização preservando auditoria/extratos), presign R2, conectores Drive/OneDrive **somente leitura** e offboarding limpo.
- `apps/api/app/main.py` — injeção de `TokenVault` e `PublicApiService` e registro dos novos routers.
- `apps/api/tests/` — atualizado `test_route_aal2_introspection.py` (`>= 28` rotas sensíveis) + 3 novas suítes (`test_clients_brands_budget_and_lgpd.py`, `test_public_apis_cache_and_fallback.py`, `test_r2_integrations_and_offboarding.py`).

### `apps/web` (Next.js 15)
- `apps/web/src/components/layout/AppShell.tsx` e `src/middleware.ts` — navegação e proteção para `/clientes-marcas`.
- `apps/web/src/app/clientes-marcas/page.tsx` — tela executiva em abas (Configuração/Presets/Budget Cap/Consulta Pública, Preços, LGPD, Arquivos & Conectores e Encerramento com `<dialog>` nativo de confirmação).
- `apps/web/src/__tests__/clients-brands.test.ts` — testes Vitest dos adaptadores compartilhados.

## Resultados dos Quality Gates (Fase 3)

| Gate | Resultado |
|---|---|
| `ruff check --config apps/api/pyproject.toml apps/api` | `[OK]` All checks passed |
| `mypy --config-file apps/api/pyproject.toml apps/api/app` | `[OK]` Success: no issues found in 37 source files |
| `pytest -c apps/api/pyproject.toml apps/api/tests -v` | `[OK]` 30 passed (incl. introspecção `>= 28` rotas sensíveis com `require_aal2`) |
| `pnpm typecheck` | `[OK]` `@gadap/shared` e `@gadap/web` sem erros |
| `pnpm lint` | `[OK]` No ESLint warnings or errors |
| `pnpm test` | `[OK]` Vitest `4 passed` (`clients-brands.test.ts`, `switch-brand.test.ts`) |
| `pnpm build` | `[OK]` Next.js 15.2.8 build de produção (10 rotas, incl. `/clientes-marcas`) |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed (110 files scanned; `.env` e `.env.local` ignorados pelo Git) |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed (26 user-facing files scanned) |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 7 migrações, 26 tabelas com `ENABLE + FORCE RLS`, 16 funções `SECURITY DEFINER` |

## Pendências Conhecidas

1. **Revisar e autorizar `git push`** — 3 commits locais à frente de `origin/main` (Fases 1, 2 e 3).
2. **Preencher credenciais externas no `.env` / `apps/web/.env.local`** (Supabase, R2, Meta, e-mail real) para rodar `python -m pytest supabase/tests/test_rls_live.py -v` e plugar `PostgresPlatformRepository` real.
3. **FFmpeg / ffprobe** — instalar no host antes da **Fase 5**.

## Próximo Passo Recomendado

Aprovar o início da **Fase 4 — Estúdio de Produção & Revisão (`REEL`, `CAROUSEL`, `IMAGE`, `STORY`), concorrência otimista (`version`/`409`), prévia econômica `540×960`, agentes/QA internos, aprovação dupla + `strict_four_eyes`, invalidação de `snapshot_hash` e Séries & Temporadas**.
