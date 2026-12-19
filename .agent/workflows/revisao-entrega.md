---
description: Workflow obrigatório de revisão de entrega e quality gates ao encerrar cada fase (P-04).
---

# Workflow: Revisão de Entrega por Fase (P-04)

Execute todos os gates abaixo antes de declarar uma fase concluída ou realizar commit.

## 1. Qualidade Estática
- [ ] `pnpm lint` (quando pacotes web/shared existirem).
- [ ] `pnpm typecheck` (quando pacotes TypeScript existirem).
- [ ] `ruff check` e `mypy`/`pyright` (quando `apps/api` ou `apps/worker` existirem).

## 2. Gates de Governança e Segurança
- [ ] `python scripts/check_secrets.py --self-test` e `python scripts/check_secrets.py` (exit `0`).
- [ ] `python scripts/check_ux_writing.py --self-test` e `python scripts/check_ux_writing.py` (exit `0`).
- [ ] Conferir que `.env` com segredos reais **não** aparece em `git status` / `git ls-files`.

## 3. Testes Automatizados
- [ ] Testes unitários e de integração da fase aprovada.
- [ ] Testes de isolamento cross-brand, RBAC e MFA `aal2` (incluindo `403` auditado em `audit_logs`).
- [ ] Testes de mascaramento financeiro no Portal do Cliente (ausência de chaves de custo/margem/prompt/log).
- [ ] Testes das regras anti-retrabalho aplicáveis à fase.

## 4. Build & Smoke Check
- [ ] `pnpm build` (quando `apps/web` existir).
- [ ] Verificação de importação/carregamento da API FastAPI e do Worker (quando existirem).

## 5. Atualização Obrigatória do Handoff
- [ ] Atualizar `HANDOFF.md` com:
  - Resumo da fase concluída e status dos gates executados.
  - Lista de arquivos criados/alterados.
  - Pendências conhecidas (ex.: `.env`, `ffmpeg`, `git push`).
  - Próximo passo exato recomendado.
- [ ] Confirmar escopo limpo com `git status` antes de criar commit local. Não fazer `git push` sem confirmação do usuário.
