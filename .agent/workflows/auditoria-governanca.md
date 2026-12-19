---
description: Workflow de auditoria de segurança, isolamento multi-marca, MFA, mascaramento e UX executivo (P-03).
---

# Workflow: Auditoria de Governança (P-03)

Execute este checklist **antes de aprovar mudanças** em migrações SQL, autenticação/MFA, Portal do Cliente, faturamento, Central de E-mail, empacotamento `.ZIP` ou troca de marca.

## 1. Isolamento Multi-Marca (`brand_profile_id`)
- [ ] Toda nova tabela de negócio possui `brand_profile_id NOT NULL` com `ENABLE` e `FORCE ROW LEVEL SECURITY`.
- [ ] Rotas autenticadas validam o header `X-Brand-Profile-Id` contra `brand_memberships` **e** contra o `brand_profile_id` do registro alvo (divergência retorna `403` + `audit_logs`).
- [ ] Troca de marca (`switchBrand`) limpa TanStack Query, stores, sininho, `Ctrl+K`, rascunhos em memória, aborta requests via `AbortController`, executa `router.refresh()` e notifica outras abas via `BroadcastChannel('gadap-brand-context')`.
- [ ] Rascunhos locais usam chave particionada `draft:{user_id}:{brand_profile_id}:{item_id}`.

## 2. Dupla Barreira MFA (`aal2`)
- [ ] Rotas sensíveis (`SUPER_ADMIN`, `ADMIN_MASTER`, `FINANCEIRO`, Meta Graph API, `strict_four_eyes`, `brand_pricing_rules`, borderô, offboarding, revogação de tokens, kill switch, Central de E-mail) declaram `Depends(require_aal2)`.
- [ ] Teste automatizado de introspecção de rotas FastAPI passa sem lacunas.
- [ ] Políticas RLS avaliam `public.is_aal2()` propagando claims JWT reais (sem bypass silencioso via `service_role`).
- [ ] Usuários sensíveis em `aal1` ficam restritos a `/acesso/configurar-mfa` e recebem `403` auditado em rotas de negócio.

## 3. Mascaramento Financeiro no Portal do Cliente
- [ ] `CLIENTE_PORTAL` não possui `SELECT` direto nas tabelas-base de custos internos, tokens, margem, prompts ou logs técnicos.
- [ ] Leitura do Portal do Cliente usa apenas RPCs `SECURITY DEFINER` (`SET search_path = public, pg_catalog`) + DTOs mascarados.
- [ ] `notifications.client_visible` é `FALSE` por padrão para alertas operacionais, Budget Cap e falhas técnicas.
- [ ] Manifesto JSON do pacote `.ZIP` não contém prompts, custos, tokens nem logs FFmpeg.
- [ ] Templates de e-mail estão segregados por audiência (`INTERNAL` vs. `CLIENT_PORTAL`).

## 4. Zero Senhas em Trânsito & Segredos
- [ ] Executar `python scripts/check_secrets.py` (código de saída `0`).
- [ ] Convites e redefinições usam apenas link de uso único (`token_hash` SHA-256 + expiração curta) com DTO `extra="forbid"`.
- [ ] Nenhum log HTTP, worker ou registro de `audit_logs` inclui `?token=...`, senha ou credencial SMTP/OAuth2/Meta/R2.
- [ ] Em `APP_ENV != production`, disparos Meta estão bloqueados e 100% dos e-mails vão para `SUPER_ADMIN_TEST_EMAIL`.

## 5. UX Writing Executivo
- [ ] Executar `python scripts/check_ux_writing.py` (código de saída `0`).
- [ ] Nenhum código interno (`T-00`..`T-10`, `AG-01`..`AG-04`, `QA-02`, `QA-03`), enum cru ou nome de coluna aparece em UI, e-mails, sininho, mensagens de erro ou ajuda contextual (`?`).

## 6. As 8 Regras de Ouro Anti-Retrabalho
- [ ] Concorrência otimista (`version` -> `409 Conflict`).
- [ ] Proteção contra job zumbi (revalida `snapshot_hash` e `version` antes de etapa paga e gravação final).
- [ ] Cancelamento real de jobs/FFmpeg em andamento ao editar/arquivar peça.
- [ ] Budget Cap mensal atômico (`SELECT ... FOR UPDATE`, alertas em 80% e 100%).
- [ ] Snapshot financeiro congelado em extratos fechados (`CONSOLIDATED` imutável).
- [ ] Validação real de mídia pré-fila (*magic bytes* + `ffprobe` com timeout).
- [ ] Virada de dia/mês convertendo `UTC -> brand.timezone`.
- [ ] Offboarding limpo preservando histórico e `audit_logs`.
