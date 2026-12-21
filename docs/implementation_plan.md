# Plano Mestre Consolidado & Auditado — GADAP Studio

> **Referência original:** `docs/Caderno_Mestre_Consolidado_GADAP_Studio.pdf`  
> **Regras permanentes:** `.agent/rules/governanca-mvp.md`  
> **Status:** Auditado (P-03) — 9 riscos críticos/altos/médios mitigados no desenho antes da codificação.

---

## 1. Diagnóstico Inicial & Decisões de Ambiente

| Item | Estado | Decisão |
|---|---|---|
| Repositório remoto | `https://github.com/gadapfiscalhub-boop/GADAP_Insta.git` | Branch `main`; commits locais até aprovação explícita de `git push` |
| Node / pnpm | `v24.14.1` / `10.1.0` | Monorepo gerenciado por `pnpm` workspace |
| Python | `3.14.4` | Scripts em `scripts/` apenas stdlib; venv isolado para `apps/api` e `apps/worker` |
| FFmpeg / ffprobe | Não instalado no host | Instalar antes da Fase 5; adapters mockáveis para testes unitários/CI |
| Motor de Vídeo Programático | `edge-tts`, `faster-whisper`, `Pillow`/`av`/`playwright` não instalados no host | Venv isolado em `apps/worker` (Python 3.12 se `ctranslate2`/`av` não tiverem wheel `cp314` Windows), `health_check.py` pré-flight e adapters plugáveis/mockáveis |
| Supabase (PostgreSQL 17.12) | **Conectado e 8/8 migrações aplicadas ao vivo** | `26/26` tabelas com `ENABLE + FORCE RLS`; `6/6` testes `test_rls_live.py` aprovados |
| Provedor de e-mail | `@zohomail.com` ou `@outlook.com` | `EmailTransportAdapter` plugável com 3 drivers: `smtp_tls` (Zoho Mail / SMTP genérico), `microsoft_graph_oauth2` (Outlook/M365 — evita Basic Auth descontinuado) e `api_transactional` (ZeptoMail / Resend / SES) |

---

## 2. Arquitetura & Fluxo Técnico

```mermaid
flowchart LR
    U["Usuários (Agência / Cliente)"] --> WEB["Next.js Web App<br/>(apps/web)"]
    WEB -->|"JWT + aal2 + X-Brand-Profile-Id"| API["FastAPI Core API<br/>(apps/api)"]
    WEB -->|"Auth / MFA / RPCs Seguras"| SB["Supabase<br/>(PostgreSQL + RLS + Auth)"]
    API --> SB
    API -->|"APIs Públicas c/ Cache"| PUB["BrasilAPI / OpenCEP / ViaCEP / IBGE"]
    API -->|"Jobs & Fila"| WORKER["Worker Python<br/>(Edge TTS + Faster-Whisper + Composer + FFmpeg)"]
    WORKER -->|"Validação Real / Renders / .ZIP"| R2["Cloudflare R2<br/>(Retenção Programada)"]
    WORKER -->|"Publicação Idempotente (só prod)"| META["Meta Graph API"]
    API -->|"Central de E-mail (Adapter)"| MAIL["Zoho / Outlook Graph / API Transacional"]
```

---

## 3. Fases de Execução Controlada

### Fase 0 — Bootstrap do Repositório, Governança Permanente (P-01) e Workflows (P-03) ✅
- Git `main` vinculado a `origin` (`GADAP_Insta.git`), `.gitignore`, cópia do PDF mestre em `docs/`.
- `.agent/rules/governanca-mvp.md` (P-01).
- `AGENTS.md`, `HANDOFF.md`, `docs/implementation_plan.md`, `docs/ux-glossary.md`.
- `.agent/workflows/auditoria-governanca.md` e `.agent/workflows/revisao-entrega.md` (P-03).
- `scripts/check_ux_writing.py` e `scripts/check_secrets.py` (stdlib Python, com `--self-test`).
- `package.json`, `pnpm-workspace.yaml`, `.env.example`.
- Commit inicial local em `main` (sem `git push`).

### Fase 1 — Migrações Supabase, RLS, `audit_logs` Imutável e RPCs do Portal do Cliente
- `0001_core_auth_rbac_brands.sql`: `organizations`, `brand_profiles` (`timezone` IANA, `strict_four_eyes`, `status`, `monthly_render_cap`, `monthly_revision_cap`), `user_profiles`, `brand_memberships`, `invite_tokens` (apenas `token_hash` SHA-256, `expires_at`, `used_at`, `revoked_at` — zero senhas).
- `0002_audit_logs_immutable.sql`: `audit_logs` append-only + trigger `BEFORE UPDATE OR DELETE` + `REVOKE UPDATE, DELETE`.
- `0003_content_series_approvals.sql`: `seasons`, `episodes`, `content_items` (`REEL|CAROUSEL|IMAGE|STORY`, estados oficiais, `version` otimista, `snapshot_hash`, `editorial_approved_by`, `final_approved_by`), constraint `strict_four_eyes` e trigger de invalidação pós-edição (`snapshot_hash` invalidado → volta a `DRAFT`, incrementa `version`, pausa agendamentos em `PAUSED_ON_EDIT`).
- `0004_jobs_calendar_media_lgpd.sql`: `media_assets` (metadados reais validados + classe de retenção R2), `render_jobs` (`snapshot_hash`, `content_version`, `ECONOMY_540X960 | FINAL_PAID`, cancelamento), `publication_schedules` (`UTC`, `idempotency_key`, fallback `.ZIP`), `lgpd_consents` (data/hora, IP, responsável), `brand_integrations` (referência a token no cofre + escopo read-only Drive/OneDrive).
- `0005_billing_snapshots_client_rpcs.sql`: `brand_pricing_rules`, `billing_periods` (`UNIQUE (brand_profile_id, billing_month)`, `ESTIMATED | CONSOLIDATED`), `billing_items` (`UNIQUE (brand_profile_id, billing_month, content_item_id)`, `series_id`, preços/custos congelados), trigger bloqueando alteração em período `CONSOLIDATED` (Regra #5), função de agrupamento `UTC -> brand.timezone` (Regra #7), lock transacional `SELECT ... FOR UPDATE` para Budget Cap (Regra #4) e **funções RPC `SECURITY DEFINER`** (`SET search_path = public, pg_catalog`) exclusivas para o Portal do Cliente (sem `SELECT` direto nas tabelas-base).
- `0006_email_hub_notifications_health.sql`: `email_domains`, `email_templates` (com `audience`: `INTERNAL | CLIENT_PORTAL`), `email_queue` (`idempotency_key UNIQUE`, `redirected_to_staging`), `email_suppressions`, `notifications` (`client_visible BOOLEAN NOT NULL DEFAULT FALSE`), `external_api_cache`, `health_heartbeats`.
- `0007_rls_policies_and_aal2.sql`: `public.jwt_aal()`, `public.is_aal2()`, `public.is_super_admin()`, `public.has_brand_role(...)`, `public.is_client_portal_role(...)` e `FORCE ROW LEVEL SECURITY` em todas as tabelas.
- `supabase/tests/`: suíte pronta para rodar ao configurar `.env` (isolamento cross-brand, bloqueio `aal1`, imutabilidade de `audit_logs`, `strict_four_eyes`, anti-duplicidade de extratos, congelamento financeiro, bloqueio de acesso direto de `CLIENTE_PORTAL` e validação das RPCs mascaradas).

### Fase 2 — Acesso, MFA `aal2`, Troca Limpa de Marca e Administração da Plataforma (`T-00`, `T-00B`)
- **API (`apps/api`)**: validação JWT Supabase + propagação de claims para RLS + `require_aal2` + `require_brand_context` (`X-Brand-Profile-Id` validado contra `brand_memberships` e recurso alvo) + auditoria automática de `403`.
- **Teste de introspecção de rotas CI**: falha se qualquer rota sensível não declarar `require_aal2`.
- **Convites sem senha**: DTOs com `extra="forbid"`, token apenas como hash SHA-256, expiração curta (24h convite / 30 min redefinição), nunca logar query string ou token.
- **Administração da Plataforma** (`SUPER_ADMIN` + `aal2`): empresas/parceiros, gestão de Super Admins, `kill switch` de sessões e **Central de E-mail** com `EmailTransportAdapter` (`smtp_tls`, `microsoft_graph_oauth2`, `api_transactional`), fila idempotente, supressão, auditoria e redirecionamento obrigatório de 100% dos e-mails para `SUPER_ADMIN_TEST_EMAIL` quando `APP_ENV != production`.
- **Web (`apps/web`)**: login, aceite de convite, onboarding MFA obrigatório (`/acesso/configurar-mfa` enquanto `aal1`), faixa de ambiente (`APP_ENV`), seletor de marca com `switchBrand()` (limpa TanStack Query, stores, sininho, `Ctrl+K`, rascunhos em memória, `AbortController`, `router.refresh()`, `cache: 'no-store'` e `BroadcastChannel('gadap-brand-context')`).

### Fase 3 — Clientes & Marcas (`T-08`), LGPD, APIs Públicas Gratuitas e Offboarding Limpo
- Pré-cadastro por ramo, fuso IANA, `strict_four_eyes`, tabela de preços e Budget Cap mensal atômico (`SELECT ... FOR UPDATE`, alertas em 80%/100%).
- Aceite LGPD de imagem/voz (data/hora, IP, responsável); rotina de exportação e anonimização de PII editável preservando `audit_logs` e extratos fechados.
- APIs públicas gratuitas com cache em PostgreSQL, fallback manual silencioso e alerta na 3ª falha consecutiva: BrasilAPI (CNPJ inclusive alfanumérico, feriados, bancos), OpenCEP → ViaCEP, IBGE (UF/municípios).
- Upload direto pré-assinado no R2 (TTL 5–15 min escopado por marca) + interface preparada para conectores OAuth opcionais Google Drive / OneDrive somente leitura restritos à pasta da marca/projeto.
- Offboarding limpo (Regra #8): cancela agendamentos futuros e jobs ativos, revoga tokens Meta/Drive/OneDrive, encerra sessões e preserva histórico e `audit_logs`.

### Fase 4 — Estúdio de Produção & Revisão (`T-01–06`), Agentes/QA e Séries (`T-10`)
- Multi-formato (`REEL`, `CAROUSEL`, `IMAGE`, `STORY`) com rascunho local particionado por `draft:{user_id}:{brand_profile_id}:{item_id}`.
- Concorrência otimista (`version`, `409 Conflict`).
- Esquema validado **`style_sheet.json`** (Pydantic v2 + tabela opcional `brand_style_sheets` com `brand_profile_id NOT NULL` e `ENABLE + FORCE RLS`) e ingestão de 2–3 Reels de referência em `style_references/` para geração de Folha de Estilo (conteúdo interno, invisível ao Portal do Cliente).
- Endpoint de **preview programático (`POST /api/v1/studio/items/{id}/preview`)** enfileirando render econômico **`540×960` (`ECONOMY_540X960`)** com retenção R2 de **30 dias**, sem acionar render final `1080×1920` ou lip-sync pago antes da Aprovação 1.
- Agentes de produção (`AG-01`..`AG-04`) e verificação automatizada (`QA-02`/`QA-03`), overlay de crop/safe zones e validação `recap`/`cliffhanger` antes da Aprovação 2 (prompts/logs invisíveis ao Portal do Cliente).
- Aprovação dupla + `strict_four_eyes` + invalidação de `snapshot_hash` pós-edição + cancelamento real de jobs em fila/execução.
- Séries & Temporadas: bíblia da temporada, referências visuais ancoradas, `recap`/`cliffhanger`, alerta controlado no episódio seguinte e agendamento encadeado.

### Fase 5 — Worker Python + Motor de Vídeo Programático (Reels), Cloudflare R2, Calendário (`T-09`) e Meta + Fallback `.ZIP`
- **Motor de Vídeo Programático (Reels 9:16, open-source / custo SaaS zero)** — 4 ferramentas base atrás de adapters plugáveis e mockáveis (`TtsAdapter`, `TranscriberAdapter`, `FrameComposerAdapter`, `FfmpegMuxerAdapter`):
  - **Edge TTS (`edge-tts`)**: síntese de voz neural em PT-BR a partir do roteiro aprovado.
  - **Whisper (`faster-whisper`)**: transcrição do áudio gerado ou enviado pelo usuário com timestamps por palavra para legendas dinâmicas (`.srt` / `.ass` / JSON).
  - **HyperFrames / Camada Programática de Composição de Frames** (`Pillow` + filtros FFmpeg; adapter opcional HTML/Playwright): slides 9:16, animações de texto, overlays de marca, safe zones e transições dirigidas por `style_sheet.json`.
  - **FFmpeg**: corte, mixagem de áudio/trilha, aplicação das legendas estilizadas, compilação dos frames e exportação em MP4 (`H.264`, `AAC`, `30fps`) em dois perfis governados: **`540×960` (`ECONOMY_540X960`)** pré-Aprovação 1 e **`1080×1920` (`FINAL_PAID`)** somente pós-Aprovação 1 (trava garantida pelo trigger de `render_jobs`).
- **Isolamento Multi-Tenant de Diretórios por Marca** sob raiz configurável `STUDIO_STORAGE_ROOT` (ex.: `/storage/studio/{brand_id}/` em container ou `./tmp/studio/{brand_id}/` local), validação estrita anti-path traversal (`Path.resolve()`), limpeza obrigatória de `temp_work/` em bloco `finally:` e persistência durável no **Cloudflare R2** (`brands/{brand_profile_id}/...`):
  - `raw_media/` — vídeos brutos, áudios enviados, fotos de obra/produto.
  - `style_references/` — 2 a 3 Reels de referência para extração de estilo.
  - `style_sheets/` — JSON/Markdown da Folha de Estilo gerada pela IA (estritamente interno).
  - `temp_work/` — intermediários (áudio TTS, `.srt`/`.ass`, frames), limpos após render, cancelamento ou erro.
  - `exports/` — MP4 finais prontos para upload no R2 e vínculo ao Calendário de Publicações.
- **Script de Health-Check (`apps/worker/scripts/health_check.py`)**: valida `ffmpeg`, `ffprobe`, `edge-tts`, `faster-whisper`, composer de frames e permissão de escrita em `STUDIO_STORAGE_ROOT`, alimentando `health_heartbeats` (alerta watchdog > 10 min).
- Validação real de mídia pré-fila (Regra #6): *magic bytes*/MIME real, tamanho, duração máxima, codec e proporção via `ffprobe` com timeout rígido.
- Trava LGPD de voz/imagem (`lgpd_consents`) verificada antes de síntese/publicação com identidade de cliente.
- Proteção contra job zumbi (Regra #2): revalidação de `snapshot_hash`, `version` e cancelamento entre **cada etapa** do pipeline (TTS → Whisper → Frames → FFmpeg → R2), mais `terminate()` real no processo FFmpeg (Regra #3) e consumo atômico do Budget Cap (Regra #4).
- Retenção Cloudflare R2: prévias 30 dias, brutos 90 dias pós-publicação, pacotes finais (`.ZIP` + mídia final + manifesto público sem prompts/style sheets/custos/logs) 24 meses; `audit_logs` e extratos fechados permanentes.
- Calendário de Publicações: `UTC` no banco, exibição no fuso da marca, intervalo mínimo de 3h no feed, janela de silêncio 22:00–07:00, aviso de feriados e virada de dia no fuso local (Regra #7).
- Meta Graph API idempotente (bloqueada fora de `production`), fallback automático `.ZIP` em 30 min (`FAILED_FALLBACK`).
- Saúde & Alertas Proativos: token Meta (15d, 7d, 24h), worker FFmpeg parado > 10 min, API pública com 3 falhas consecutivas.

### Fase 6 — Faturamento & Extratos (`T-07`), Portal do Cliente e Experiência Transversal
- Fechamento em dois momentos (estimado → consolidado), anti-duplicidade, agrupamento por série, snapshot congelado (Regra #5), corte mensal no fuso local (Regra #7).
- Portal do Cliente via RPCs `SECURITY DEFINER` + DTOs mascarados (teste inspecionando ausência de chaves proibidas em todos os payloads do portal).
- Central de Avisos (Sininho) escopada à marca (*Críticos*, *Aprovações*, *Financeiro*, *Séries*, *Sistema*, `client_visible = false` por padrão).
- Ajuda Contextual (`?`) sensível à tela/papel, glossário executivo, checklists e tour guiado.
- Paleta de Comandos (`Ctrl+K`) filtrada por permissão, `aal2` e marca ativa.
- Acabamento operacional e execução completa dos gates P-04.

---

## 4. Registro de Auditoria Preventiva (P-03) — 12 Riscos Mitigados

| # | Risco Identificado | Severidade | Mitigação Incorporada |
|---|---|---|---|
| 1 | Views `security_invoker` quebrando com `REVOKE SELECT` nas tabelas-base | Crítico | RPCs `SECURITY DEFINER` (`SET search_path = public, pg_catalog`) + DTOs mascarados |
| 2 | Vazamento indireto (Sininho, manifesto `.ZIP`, `Ctrl+K`, e-mails) | Alto | `client_visible = false` padrão, manifesto `.ZIP` público sem prompts/custos/logs, templates por audiência |
| 3 | Operações sensíveis fora do escopo inicial de `aal2` | Alto | Incluir `strict_four_eyes`, `brand_pricing_rules`, borderô, offboarding, revogação de tokens e config de e-mail |
| 4 | Bypass de RLS via `service_role` no FastAPI | Crítico | Introspecção CI de rotas exigindo `require_aal2` + propagação de claims JWT para o PostgreSQL |
| 5 | Primeiro acesso de perfil sensível em `aal1` | Médio | Onboarding MFA obrigatório (`/acesso/configurar-mfa`) com bloqueio `403` auditado nas rotas de negócio |
| 6 | Restrição Basic Auth no `@outlook.com` / limites DMARC em `@zohomail.com` | Alto | `EmailTransportAdapter` plugável (`smtp_tls`, `microsoft_graph_oauth2`, `api_transactional`); credenciais só no `.env`/cofre |
| 7 | Vazamento de token de convite em logs/payload | Alto | DTO `extra="forbid"`, `SHA-256(token)`, expiração curta e proibição de logar query string/token |
| 8 | Vazamento entre abas, `localStorage` e cache SSR na troca de marca | Alto | `draft:{user}:{brand}:{item}`, `BroadcastChannel('gadap-brand-context')`, `X-Brand-Profile-Id`, `router.refresh()` e `cache: 'no-store'` |
| 9 | Códigos internos/enums escapando por API/e-mails/sininho/ajuda | Médio | `scripts/check_ux_writing.py` ampliado para UI, mensagens user-facing da API, templates de e-mail, avisos e ajuda |
| 10 | Render `1080×1920` disparado antes da Aprovação 1 ou durante edição (job zumbi / desperdício) | Alto | Perfis `ECONOMY_540X960` (pré-Aprovação 1) vs `FINAL_PAID` (pós-Aprovação 1) + checkpoint de `snapshot_hash`/`version` entre cada etapa (TTS → Whisper → Frames → FFmpeg → R2) + `terminate()` |
| 11 | Vazamento cross-brand em `/storage/studio/{brand_id}/` ou acúmulo em `temp_work/` | Alto | `brand_id` validado via `require_brand_context`, `Path.resolve()` anti-traversal, limpeza obrigatória de `temp_work/` em `finally:` e persistência durável apenas no R2 escopado por marca |
| 12 | Wheels nativos (`ctranslate2`/`av`/`ffmpeg`) indisponíveis no Windows Python 3.14 | Médio | `apps/worker/scripts/health_check.py` pré-flight, venv isolado do worker (Python 3.12 se necessário) e adapters mockáveis para CI/testes offline |
