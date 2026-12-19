# Suíte de Testes Supabase — Fase 1

## 1. Validação Estática Offline (sem banco)

Roda imediatamente com Python stdlib:

```powershell
python supabase/tests/test_migrations_static.py
```

Valida:
- Padrão oficial de 14 dígitos nos 7 arquivos em `supabase/migrations/`.
- `ENABLE ROW LEVEL SECURITY` e `FORCE ROW LEVEL SECURITY` em **todas** as 26 tabelas `public.*`.
- Ausência de `auth.role()`, `user_metadata` e `raw_user_meta_data`.
- `SET search_path = ''` e `REVOKE ALL ... FROM PUBLIC, anon` em todas as funções `SECURITY DEFINER`.
- Políticas `FOR UPDATE` sempre com `USING` e `WITH CHECK`, e todas com `TO authenticated`.
- Imutabilidade de `audit_logs`, `billing_periods` e `billing_items` consolidados.
- Ausência de colunas de senha em `invite_tokens`.
- Ausência de custos internos, tokens, margem, prompts e logs nas RPCs `get_client_portal_*`.
- Invariantes das 8 Regras de Ouro (`strict_four_eyes`, job zumbi, cascata `PAUSED_ON_EDIT`/`CANCELLED`, anti-duplicidade e Budget Cap atômico `FOR UPDATE`).

## 2. Testes Reais de RLS & Governança (com `.env`)

Após criar o `.env` local (a partir de `.env.example`) com `DATABASE_URL` apontando para o Supabase de desenvolvimento/staging:

```powershell
python -m pip install -r supabase/tests/requirements.txt
python -m pytest supabase/tests/test_rls_live.py -v
```

Todos os testes executam dentro de transações revertidas (`rollback`), sem deixar dados de teste no banco.
