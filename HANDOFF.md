# HANDOFF.md — GADAP Studio

Resumo vivo de retomada do projeto. Atualize este arquivo ao final de cada fase concluída.

---

## Status Atual

- **Última entrega:** Configuração local do **Supabase** (chaves modernas `publishable`/`secret`, `JWKS ES256`) + validação read-only de conectividade ao vivo (**PostgreSQL 17.12** e **JWKS HTTP 200**).
- **Fases concluídas:**
  - Fase 0 — Bootstrap, governança permanente (P-01) e workflows (P-03) (`e09428f`, em `origin/main`).
  - Fase 1 — Migrações Supabase, RLS, `aal2`, `audit_logs` imutável e RPCs mascaradas (`e99d5e1`, commit local pendente de `git push`).
  - Fase 2 — Acesso, MFA `aal2`, troca limpa de marca, Administração da Plataforma e Central de E-mail (`f7eec50`, commit local pendente de `git push`).
  - Fase 3 — Clientes & Marcas, LGPD, Budget Cap atômico, APIs públicas gratuitas, R2 SigV4 e offboarding limpo (`c9f3a23`, commit local pendente de `git push`).
- **Branch / Remoto:** `main` → `https://gadapfiscalhub-boop/GADAP_Insta.git`.
- **Commit desta atualização:** local apenas (nenhum `git push` executado).

## Chaves Locais & Supabase (ZERO segredos neste arquivo)

| Arquivo | Status |
|---|---|
| `.env` (gitignored) | Configurado localmente com `TOKEN_ENCRYPTION_KEY` (Fernet), `SUPABASE_JWT_SECRET`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWKS_URL` e `DATABASE_URL` |
| `apps/web/.env.local` (gitignored) | Configurado localmente com `NEXT_PUBLIC_APP_ENV`, `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL` e `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` |
| `.env.example` (rastreado) | Atualizado apenas com nomes vazios das novas variáveis (`SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWKS_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`) |

### Verificação Read-Only ao Vivo (Supabase)
- **JWKS:** `HTTP 200`, `1` chave ativa (`alg = ES256`).
- **PostgreSQL:** conectado diretamente via IPv6 (`PostgreSQL 17.12`, `db = postgres`, `public.brand_profiles = False` — banco limpo, aguardando aplicação das 7 migrações da Fase 1).

> **Recomendação de segurança:** como a senha do banco e a `SUPABASE_SECRET_KEY` foram coladas no chat, considere rotacioná-las posteriormente no painel do Supabase após concluir os testes iniciais.

## Alterações desta Entrega

- `package.json` & `pnpm-lock.yaml` — instalado CLI oficial da Cloudflare **`cf` (`^1.2.0`)** como `devDependency` na raiz do workspace, com scripts `pnpm cf` e `pnpm cf:whoami`.
- `AGENTS.md` — documentado uso oficial do CLI `cf` (sem Wrangler neste repositório).
- `.env.example` — documentadas as chaves modernas `publishable`/`secret`/`JWKS`.
- `scripts/check_secrets.py` — adicionada detecção de `sb_secret_*` em arquivos rastreados/do repositório (com teste em `--self-test`).
- `apps/api/app/core/config.py` — adicionados `supabase_publishable_key`, `supabase_secret_key`, `supabase_jwks_url` e properties `effective_supabase_*`.
- `apps/api/app/core/security.py` — verificação JWT híbrida: **JWKS assimétrico (`ES256`/`RS256`/`EdDSA`)** com cache `PyJWKClient` + fallback `HS256` local.
- `apps/api/app/modules/platform_admin/session_revoker.py` & `apps/api/app/main.py` — usam `effective_supabase_secret_key`.
- `apps/api/tests/test_auth_mfa_and_invites.py` — novo teste `test_decode_supabase_jwt_supports_es256_jwks`.
- `apps/web/src/lib/supabase/{client,server}.ts` & `src/middleware.ts` — suporte automático a `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.

## Resultados dos Quality Gates

| Gate | Resultado |
|---|---|
| `ruff check --config apps/api/pyproject.toml apps/api` | `[OK]` All checks passed |
| `mypy --config-file apps/api/pyproject.toml apps/api/app` | `[OK]` Success: no issues found in 37 source files |
| `pytest -c apps/api/pyproject.toml apps/api/tests -v` | `[OK]` 31 passed (incl. verificação ES256 JWKS) |
| `pnpm typecheck` | `[OK]` `@gadap/shared` e `@gadap/web` sem erros |
| `pnpm lint` | `[OK]` No ESLint warnings or errors |
| `pnpm test` | `[OK]` Vitest `4 passed` |
| `pnpm build` | `[OK]` Next.js 15.2.8 build de produção (10 rotas) |
| `python scripts/check_secrets.py --self-test` & `check_secrets.py` | `[OK]` passed (112 files scanned; detecta `sb_secret_*`) |
| `python scripts/check_ux_writing.py --self-test` & `check_ux_writing.py` | `[OK]` passed (26 user-facing files scanned) |
| `python supabase/tests/test_migrations_static.py` | `[OK]` 7 migrações, 26 tabelas com `ENABLE + FORCE RLS`, 16 funções `SECURITY DEFINER` |

## Pendências Conhecidas

1. **Aplicar migrações da Fase 1 no Supabase real** (ainda não existem tabelas `public.*`): autorizar **`git push`** para `main` (aciona Supabase for GitHub) **ou** autorizar execução direta das 7 migrações SQL e em seguida rodar `python -m pytest supabase/tests/test_rls_live.py -v`.
2. **Credenciais externas opcionais ainda pendentes:** Cloudflare R2 (`R2_*`), Meta Graph API (`META_*`), OAuth Google Drive/OneDrive e e-mail real (`SMTP_*` / `MS_GRAPH_*` / `EMAIL_API_*`).
3. **FFmpeg / ffprobe** — instalar no host antes da **Fase 5**.

## Próximo Passo Recomendado

1. Confirmar se deseja **`git push`** (Fases 1–3 + suporte JWKS) para acionar as migrações no Supabase for GitHub e rodar `test_rls_live.py` no banco real.
2. Aprovar o início da **Fase 4 — Estúdio de Produção & Revisão, concorrência otimista (`version`/`409`), prévia econômica `540×960`, agentes/QA internos, aprovação dupla + `strict_four_eyes`, invalidação de `snapshot_hash` e Séries & Temporadas**.
