---
description: Regras permanentes de governança, segurança, isolamento multi-marca, UX executivo e anti-retrabalho do GADAP Studio (MVP).
---

# Governança Permanente — GADAP Studio (MVP)

Estas regras são **obrigatórias** em qualquer alteração de banco de dados, API, worker, interface web, templates de e-mail, notificações ou ajuda contextual. Em caso de conflito com conveniência de implementação, **estas travas prevalecem**.

---

## 1. MFA Obrigatório (`aal2`) — Dupla Barreira

- Perfis `SUPER_ADMIN`, `ADMIN_MASTER`, `FINANCEIRO` e qualquer operação envolvendo credenciais ou disparos na **Meta Graph API** exigem autenticação multifator ativa (`aal2`).
- Exigem `aal2` também:
  - Administração da Plataforma (empresas/parceiros, gestão de Super Admins, `kill switch` de sessões, configuração de transporte da Central de E-mail).
  - Alteração de `strict_four_eyes`, `brand_pricing_rules`, fechamento/reabertura de borderô ou extratos.
  - Offboarding de marca e revogação de tokens (Meta, Google Drive, OneDrive).
- **Dupla validação obrigatória**:
  1. **Backend FastAPI**: dependency `require_aal2` em toda rota sensível (com teste automatizado de introspecção de rotas no CI).
  2. **Banco PostgreSQL / RLS**: função `public.is_aal2()` avaliada nas políticas de RLS propagando as claims JWT do usuário (nunca depender apenas de `service_role`).
- **Onboarding MFA obrigatório**: usuário sensível autenticado em `aal1` é redirecionado exclusivamente para `/acesso/configurar-mfa`; qualquer chamada de negócio retorna `403` e é registrada em `audit_logs`.

## 2. Zero Senhas em Trânsito

- **Proibido** gerar, exibir, salvar em texto claro, trafegar em API ou enviar senhas temporárias/definitivas por e-mail, WhatsApp ou tela em qualquer ambiente.
- Primeiro acesso e redefinição ocorrem **exclusivamente** via link de uso único (token assinado de expiração curta — 24h convite / 30 min redefinição — armazenado apenas como hash **SHA-256** no banco) via Supabase Auth.
- DTOs de convite e redefinição usam `extra="forbid"` (rejeitando qualquer campo `password`).
- Nunca logar query strings com token (`?token=...`), payloads de convite ou credenciais em logs HTTP, workers ou `audit_logs`.

## 3. Isolamento Estrito por Marca (`brand_profile_id`)

- Toda tabela de negócio possui `brand_profile_id NOT NULL` com `ENABLE ROW LEVEL SECURITY` e `FORCE ROW LEVEL SECURITY`.
- Toda consulta, gravação, notificação no sininho e busca no `Ctrl+K` é isolada por `brand_profile_id`.
- Header `X-Brand-Profile-Id` obrigatório nas chamadas autenticadas da API, validado contra `brand_memberships` **e** contra o `brand_profile_id` do recurso alvo (divergência retorna `403` + registro em `audit_logs`).
- **Troca limpa de marca (`switchBrand`)**:
  - Limpa imediatamente cache TanStack Query, stores Zustand, notificações, filtros/resultados de `Ctrl+K` e rascunhos em memória.
  - Aborta requisições em voo via `AbortController`.
  - Dispara `router.refresh()` e usa `cache: 'no-store'` em consultas SSR multi-marca.
  - Sincroniza troca de marca/logout entre abas via `BroadcastChannel('gadap-brand-context')`.
  - Registra a troca de marca em `audit_logs`.
- Rascunhos locais anti-perda são particionados por `draft:{user_id}:{brand_profile_id}:{item_id}` e purgados no logout/offboarding.
- URLs pré-assinadas do Cloudflare R2 têm TTL curto (5–15 min) e escopo validado por marca.

## 4. Mascaramento Financeiro no Portal do Cliente (`CLIENTE_PORTAL`)

- Proibido expor no Portal do Cliente: custo interno de API/render, rateio de tokens, margem interna, prompts de IA, logs técnicos ou dados de outras marcas.
- `CLIENTE_PORTAL` **não** tem `SELECT` direto nas tabelas-base financeiras, de IA ou de jobs técnicos. A leitura ocorre exclusivamente via **funções RPC `SECURITY DEFINER`** (`SET search_path = public, pg_catalog`, validando `auth.uid()` e `brand_memberships`) + **DTOs dedicados** no FastAPI contendo apenas campos seguros.
- `notifications.client_visible` é `FALSE` por padrão (alertas de Budget Cap, FFmpeg ou APIs públicas nunca aparecem para o cliente).
- Manifesto JSON dentro do pacote `.ZIP` contém apenas metadados editoriais públicos e hashes SHA-256 dos arquivos — zero prompts, custos, tokens ou logs técnicos.
- Templates de e-mail são segregados por audiência (`INTERNAL` vs. `CLIENT_PORTAL`).

## 5. Auditoria Imutável (`audit_logs`)

- Tabela **append-only** com trigger `BEFORE UPDATE OR DELETE` levantando exceção e `REVOKE UPDATE, DELETE` para `PUBLIC`, `authenticated` e `anon`.
- Registra obrigatoriamente: logins, eventos MFA, trocas de marca, convites, revogações, alterações de preço/borderô, aprovações/rejeições, `kill switch`, offboarding e todos os erros `403`.

## 6. UX Writing Executivo

- **Nunca** exibir códigos internos de documentação (`T-00` a `T-10`, `AG-01` a `AG-04`, `QA-02`, `QA-03`), nomes de tabelas/colunas (`brand_profile_id`, `snapshot_hash`, `audit_logs`, `strict_four_eyes`, `aal2`) ou enums crus (`DRAFT`, `PENDING_EDITORIAL`, `PENDING_FINAL`, `PUBLISHED`, `REJECTED`, `PAUSED_ON_EDIT`, `FAILED_FALLBACK`, `CLIENTE_PORTAL`, `ADMIN_MASTER`, `SUPER_ADMIN`) na interface, e-mails, avisos do sininho, mensagens de erro da API voltadas ao usuário ou ajuda contextual (`?`).
- Usar exclusivamente o dicionário oficial em `docs/ux-glossary.md` (espelhado em `packages/shared`).

## 7. Núcleo Editorial e Aprovação Dupla

- Formatos suportados: `REEL`, `CAROUSEL`, `IMAGE`, `STORY`, além de séries em episódios.
- Máquina de estados oficial: `DRAFT -> PENDING_EDITORIAL -> PENDING_FINAL -> PUBLISHED` (mais `REJECTED`, `PAUSED_ON_EDIT` e `FAILED_FALLBACK`).
- **Aprovação dupla**: nenhuma peça avança para publicação automática ou pacote `.ZIP` final sem Aprovação 1 (Editorial) e Aprovação 2 (Visual/Final).
- **`strict_four_eyes`**: quando ativo na marca, os dois aprovadores devem ser usuários distintos (`final_approved_by <> editorial_approved_by`).
- **Integridade por `snapshot_hash`**: qualquer edição pós-aprovação invalida imediatamente o `snapshot_hash`, retorna a peça a `DRAFT`, incrementa `version` e pausa agendamentos ativos em `PAUSED_ON_EDIT`.
- **Rascunho econômico (`540×960`)**: prévia da Aprovação 1 permanece em `540×960` sem acionar lip-sync pago antes da validação editorial.

## 8. As 8 Regras de Ouro Anti-Retrabalho

1. **Concorrência otimista (`version`)**: bloquear salvamento com `409 Conflict` se peça ou série foi alterada no servidor desde a abertura da tela, solicitando recarga.
2. **Proteção contra job zumbi**: workers revalidam `snapshot_hash`, `version` e status de cancelamento antes de etapa paga e antes de gravar mídia final ou alterar status.
3. **Cancelamento real de jobs em andamento**: editar ou arquivar peça com render/geração na fila cancela o job e envia `terminate()` ao processo FFmpeg para cortar custo imediatamente.
4. **Teto mensal por marca (Budget Cap)**: limite configurável de renders pagos e refações com lock transacional atômico (`SELECT ... FOR UPDATE`), alertas em **80%** e **100%**.
5. **Snapshot financeiro no histórico**: preço unitário e custo interno ficam congelados no item ao fechar o extrato; reajustes nunca recalculam períodos consolidados.
6. **Validação real de mídia pré-fila**: checar *magic bytes*/MIME real, tamanho, duração máxima, codec e proporção via `ffprobe` (com timeout) antes de enfileirar no FFmpeg ou Meta.
7. **Virada de dia e mês (`UTC -> fuso local`)**: limite diário de posts no feed e corte do fechamento mensal convertem `UTC` para o fuso IANA da marca antes de agrupar.
8. **Offboarding limpo**: desativar marca cancela agendamentos futuros e jobs ativos, revoga tokens Meta/Drive/OneDrive e encerra sessões, preservando histórico e `audit_logs`.

## 9. Parâmetros Operacionais Travados

- **Google Drive / OneDrive**: MVP com upload direto pré-assinado e link temporário. Conectores OAuth opcionais em modo **somente leitura**, restritos à pasta da marca/projeto, com tokens no cofre do servidor.
- **Retenção Cloudflare R2**:
  - Prévias (`540×960`): **30 dias**.
  - Brutos de entrada: **90 dias** após publicação.
  - Pacotes finais (`.ZIP` + mídia final + manifesto): **24 meses**.
  - `audit_logs` e extratos fechados: **permanente**.
- **LGPD (Imagem/Voz)**: aceite obrigatório em *Clientes & Marcas* (data/hora, IP e responsável). Exportação/anonimização atua apenas em PII editável, preservando integralmente `audit_logs` e extratos fechados.
- **Agenda (`Calendário de Publicações`)**: persistência em `UTC`, exibição no fuso da marca, intervalo mínimo de **3h no feed**, janela de silêncio **22:00–07:00**, alertas de feriados (BrasilAPI) e fallback automático em pacote `.ZIP` após **30 min** de falha na Meta.
- **Saúde & Alertas Proativos**: token Meta em **15 dias, 7 dias e 24h** do vencimento; worker FFmpeg parado **> 10 min**; API pública gratuita com **3 falhas consecutivas**.
- **Homologação (`APP_ENV`)**: valores `development | staging | production`. Fora de produção, bloqueia disparo real na Meta Graph API e redireciona **100%** dos e-mails para a caixa de testes do `SUPER_ADMIN`. Credenciais SMTP/OAuth2 residem apenas no `.env`/cofre do servidor.

## 10. Quality Gates Obrigatórios por Entrega (P-04)

Antes de concluir qualquer fase ou PR, executar e registrar em `HANDOFF.md`:
1. Lint e typecheck dos pacotes existentes (`pnpm lint`, `pnpm typecheck`, `ruff`, `mypy`/`pyright` quando aplicável).
2. `python scripts/check_secrets.py` (zero segredos hardcoded / zero trânsito de senhas).
3. `python scripts/check_ux_writing.py` (zero códigos internos ou enums crus em textos voltados ao usuário).
4. Testes automatizados de isolamento multi-marca, RBAC, MFA `aal2`, mascaramento financeiro e regras anti-retrabalho.
5. Build (`pnpm build` quando `apps/web` existir) e atualização de `HANDOFF.md`.
