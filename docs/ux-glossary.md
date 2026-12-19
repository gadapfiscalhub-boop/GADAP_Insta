# Glossário Executivo de UX Writing — GADAP Studio

Este documento define a **tradução oficial** entre códigos/enums internos de engenharia e os textos exibidos ao usuário na interface web, e-mails, avisos do sininho, ajuda contextual (`?`) e mensagens de erro voltadas ao usuário.

> **Regra obrigatória:** Nenhum código da coluna **Ref./Enum Interno** pode aparecer em texto visível ao usuário final.

---

## 1. Módulos e Navegação

| Ref. Interna | Nome Executivo na Interface | Rota Web |
|---|---|---|
| `T-00` | **Acesso & Seleção de Marca** | `/acesso`, `/selecionar-marca` |
| `T-00B` | **Administração da Plataforma** | `/administracao` |
| `T-01–06` | **Estúdio de Produção & Revisão** | `/estudio` |
| `T-07` | **Faturamento & Extratos** | `/faturamento` |
| `T-08` | **Clientes & Marcas** | `/clientes-marcas` |
| `T-09` | **Calendário de Publicações** | `/calendario` |
| `T-10` | **Séries & Temporadas** | `/series` |

## 2. Estados Editoriais da Peça

| Enum Interno | Rótulo Executivo na Interface | Tom Visual Sugerido |
|---|---|---|
| `DRAFT` | **Rascunho** | Neutro (cinza) |
| `PENDING_EDITORIAL` | **Aguardando Revisão Editorial** | Atenção (âmbar) |
| `PENDING_FINAL` | **Aguardando Aprovação Visual** | Destaque (azul) |
| `PUBLISHED` | **Publicado** | Sucesso (verde) |
| `REJECTED` | **Ajustes Solicitados** | Crítico (vermelho) |
| `PAUSED_ON_EDIT` | **Agendamento Pausado por Edição** | Atenção (laranja) |
| `FAILED_FALLBACK` | **Disponível para Publicação Manual** | Alerta (vermelho suave) |

## 3. Formatos de Conteúdo

| Enum Interno | Rótulo Executivo na Interface |
|---|---|
| `REEL` | **Reel** |
| `CAROUSEL` | **Carrossel** |
| `IMAGE` | **Imagem** |
| `STORY` | **Story** |

## 4. Papéis de Acesso

| Enum Interno | Rótulo Executivo na Interface |
|---|---|
| `SUPER_ADMIN` | **Administrador da Plataforma** |
| `ADMIN_MASTER` | **Diretor da Operação** |
| `EDITOR` | **Produtor de Conteúdo** |
| `APROVADOR_EDITORIAL` | **Revisor Editorial** |
| `APROVADOR_FINAL` | **Aprovador Final** |
| `FINANCEIRO` | **Gestor Financeiro** |
| `CLIENTE_PORTAL` | **Cliente** |

## 5. Estados de Faturamento & Extratos

| Enum Interno | Rótulo Executivo na Interface |
|---|---|
| `ESTIMATED` | **Fechamento Estimado** |
| `CONSOLIDATED` | **Fechamento Consolidado** |

## 6. Termos Técnicos / Agentes Proibidos na Interface

| Termo / Código Interno | Frase Executiva Recomendada |
|---|---|
| `AG-01` a `AG-04` | **Assistente de Produção** / **Apoio Editorial** |
| `QA-02`, `QA-03` | **Verificação Automática de Qualidade** |
| `strict_four_eyes` | **Revisão por duas pessoas distintas** |
| `snapshot_hash` | **Versão aprovada e protegida** |
| `brand_profile_id` | **Marca ativa** |
| `audit_logs` | **Histórico de Auditoria** |
| `aal2` | **Verificação em duas etapas ativa** |
| `version` (conflito `409`) | **Este conteúdo foi atualizado por outra pessoa. Recarregue para ver a versão mais recente.** |
| Job zumbi / cancelado | **Processamento cancelado automaticamente porque a peça foi alterada.** |
| Budget Cap 80% / 100% | **Limite mensal da marca atingiu 80% / 100%.** |
