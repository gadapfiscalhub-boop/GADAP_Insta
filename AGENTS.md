# AGENTS.md — GADAP Studio

Guia operacional para agentes de engenharia trabalhando no repositório **GADAP Studio** (`GADAP_Insta`).

## 1. Identidade e Stack Travada

O **GADAP Studio** é um SaaS multi-marca de orquestração editorial, aprovação dupla, agendamento seguro e fechamento financeiro integrado.

| Camada | Tecnologia Base |
|---|---|
| Frontend Web | Next.js (App Router, TypeScript strict, Tailwind) |
| API & Regras | FastAPI (Python 3.14, Pydantic v2) |
| Banco & Auth | Supabase (PostgreSQL + RLS + Auth + MFA `aal2`) |
| Armazenamento | Cloudflare R2 (retenção programada) |
| Processamento | Worker Python + FFmpeg |
| Publicação | Meta Graph API (fallback `.ZIP` em 30 min) |

## 2. Fontes de Verdade (Leia Antes de Agir)

1. [governanca-mvp.md](.agent/rules/governanca-mvp.md) — regras permanentes obrigatórias (P-01).
2. [implementation_plan.md](docs/implementation_plan.md) — plano mestre consolidado e auditado (Fases 0 a 6).
3. [ux-glossary.md](docs/ux-glossary.md) — mapeamento oficial de rótulos executivos em PT-BR.
4. [HANDOFF.md](HANDOFF.md) — estado atual do projeto, arquivos alterados, pendências e próximo passo.
5. Workflows P-03:
   - [auditoria-governanca.md](.agent/workflows/auditoria-governanca.md)
   - [revisao-entrega.md](.agent/workflows/revisao-entrega.md)
6. Documento original: `docs/Caderno_Mestre_Consolidado_GADAP_Studio.pdf`.

## 3. Mapa de Pastas (Monorepo)

```text
.
├── AGENTS.md
├── HANDOFF.md
├── .agent/
│   ├── rules/governanca-mvp.md
│   └── workflows/
│       ├── auditoria-governanca.md
│       └── revisao-entrega.md
├── docs/
│   ├── Caderno_Mestre_Consolidado_GADAP_Studio.pdf
│   ├── implementation_plan.md
│   └── ux-glossary.md
├── scripts/
│   ├── check_secrets.py
│   └── check_ux_writing.py
├── supabase/        # (Fase 1) migrations SQL + suíte de testes RLS
├── packages/shared/ # (Fases 2+) dicionário executivo, contratos de estado e validadores
├── apps/web/        # (Fases 2+) Next.js
├── apps/api/        # (Fases 2+) FastAPI
└── apps/worker/     # (Fase 5) Worker Python + FFmpeg
```

## 4. Comandos Locais (Windows PowerShell 5.1)

Use `;` (não `&&`) no PowerShell 5.1.

```powershell
# Gates de governança (Fase 0+)
python scripts/check_secrets.py --self-test
python scripts/check_secrets.py
python scripts/check_ux_writing.py --self-test
python scripts/check_ux_writing.py

# Scripts pnpm (conforme pacotes forem adicionados)
pnpm run check:secrets
pnpm run check:ux
pnpm run lint
pnpm run typecheck
pnpm run build

# Cloudflare CLI oficial (`cf` — não usar Wrangler neste repositório)
pnpm run cf -- --version
pnpm run cf:whoami
```

## 5. Disciplina de Entrega

- Execute **apenas a fase aprovada** do plano mestre.
- Nunca faça `git push` sem confirmação explícita do usuário.
- Nunca adicione `.env` com credenciais reais ao Git; use apenas `.env.example`.
- Nunca exiba códigos internos (`T-00`..`T-10`, `AG-01`..`AG-04`, `QA-02`, `QA-03`) ou enums crus em telas, e-mails, avisos do sininho ou ajuda contextual.
- Antes de encerrar cada fase, rode os gates de [revisao-entrega.md](.agent/workflows/revisao-entrega.md) e atualize [HANDOFF.md](HANDOFF.md).
