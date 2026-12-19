-- =============================================================================
-- Migration 0007: RLS Policies, MFA aal2 Double Barrier & Strict Brand Isolation
-- GADAP Studio — Phase 1
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Private RLS Helper Functions (not exposed via PostgREST)
-- Always check (select auth.uid()) and pin SET search_path = ''
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.jwt_aal()
RETURNS text
LANGUAGE sql
STABLE
SET search_path = ''
AS $$
  SELECT COALESCE((select auth.jwt()) ->> 'aal', 'aal1');
$$;

CREATE OR REPLACE FUNCTION app_private.is_aal2()
RETURNS boolean
LANGUAGE sql
STABLE
SET search_path = ''
AS $$
  SELECT ((select auth.uid()) IS NOT NULL) AND app_private.jwt_aal() = 'aal2';
$$;

CREATE OR REPLACE FUNCTION app_private.is_super_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1
      FROM public.user_profiles u
     WHERE u.id = (select auth.uid())
       AND u.is_super_admin = true
       AND u.status = 'ACTIVE'
  );
$$;

CREATE OR REPLACE FUNCTION app_private.is_super_admin_aal2()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT app_private.is_aal2() AND app_private.is_super_admin();
$$;

CREATE OR REPLACE FUNCTION app_private.has_brand_role(
  p_brand_id uuid,
  p_roles public.brand_role[]
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT (select auth.uid()) IS NOT NULL AND EXISTS (
    SELECT 1
      FROM public.brand_memberships m
     WHERE m.brand_profile_id = p_brand_id
       AND m.user_id = (select auth.uid())
       AND m.status = 'ACTIVE'
       AND m.role = ANY (p_roles)
  );
$$;

CREATE OR REPLACE FUNCTION app_private.has_aal2_brand_role(
  p_brand_id uuid,
  p_roles public.brand_role[]
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT app_private.is_aal2() AND app_private.has_brand_role(p_brand_id, p_roles);
$$;

CREATE OR REPLACE FUNCTION app_private.has_any_brand_membership(p_brand_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT (select auth.uid()) IS NOT NULL AND EXISTS (
    SELECT 1
      FROM public.brand_memberships m
     WHERE m.brand_profile_id = p_brand_id
       AND m.user_id = (select auth.uid())
       AND m.status = 'ACTIVE'
  );
$$;

-- Internal brand access: excludes CLIENTE_PORTAL and enforces aal2 for ADMIN_MASTER / FINANCEIRO
CREATE OR REPLACE FUNCTION app_private.has_internal_brand_access(p_brand_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT (select auth.uid()) IS NOT NULL AND EXISTS (
    SELECT 1
      FROM public.brand_memberships m
     WHERE m.brand_profile_id = p_brand_id
       AND m.user_id = (select auth.uid())
       AND m.status = 'ACTIVE'
       AND m.role <> 'CLIENTE_PORTAL'
       AND (
         m.role NOT IN ('ADMIN_MASTER', 'FINANCEIRO')
         OR app_private.is_aal2()
       )
  );
$$;

REVOKE ALL ON FUNCTION app_private.jwt_aal() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.is_aal2() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.is_super_admin() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.is_super_admin_aal2() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.has_brand_role(uuid, public.brand_role[]) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.has_aal2_brand_role(uuid, public.brand_role[]) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.has_any_brand_membership(uuid) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION app_private.has_internal_brand_access(uuid) FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION app_private.jwt_aal() TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.is_aal2() TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.is_super_admin() TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.is_super_admin_aal2() TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.has_brand_role(uuid, public.brand_role[]) TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.has_aal2_brand_role(uuid, public.brand_role[]) TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.has_any_brand_membership(uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION app_private.has_internal_brand_access(uuid) TO authenticated;

-- -----------------------------------------------------------------------------
-- Baseline privilege lockdown
-- -----------------------------------------------------------------------------
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;

-- -----------------------------------------------------------------------------
-- ENABLE + FORCE ROW LEVEL SECURITY on ALL 26 public tables
-- -----------------------------------------------------------------------------
ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organizations FORCE ROW LEVEL SECURITY;

ALTER TABLE public.brand_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_profiles FORCE ROW LEVEL SECURITY;

ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_profiles FORCE ROW LEVEL SECURITY;

ALTER TABLE public.brand_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_memberships FORCE ROW LEVEL SECURITY;

ALTER TABLE public.invite_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invite_tokens FORCE ROW LEVEL SECURITY;

ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs FORCE ROW LEVEL SECURITY;

ALTER TABLE public.seasons ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.seasons FORCE ROW LEVEL SECURITY;

ALTER TABLE public.episodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.episodes FORCE ROW LEVEL SECURITY;

ALTER TABLE public.content_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.content_items FORCE ROW LEVEL SECURITY;

ALTER TABLE public.agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_runs FORCE ROW LEVEL SECURITY;

ALTER TABLE public.media_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.media_assets FORCE ROW LEVEL SECURITY;

ALTER TABLE public.render_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.render_jobs FORCE ROW LEVEL SECURITY;

ALTER TABLE public.publication_schedules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.publication_schedules FORCE ROW LEVEL SECURITY;

ALTER TABLE public.lgpd_consents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lgpd_consents FORCE ROW LEVEL SECURITY;

ALTER TABLE public.brand_integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_integrations FORCE ROW LEVEL SECURITY;

ALTER TABLE public.brand_monthly_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_monthly_usage FORCE ROW LEVEL SECURITY;

ALTER TABLE public.brand_pricing_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_pricing_rules FORCE ROW LEVEL SECURITY;

ALTER TABLE public.billing_periods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.billing_periods FORCE ROW LEVEL SECURITY;

ALTER TABLE public.billing_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.billing_items FORCE ROW LEVEL SECURITY;

ALTER TABLE public.email_domains ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_domains FORCE ROW LEVEL SECURITY;

ALTER TABLE public.email_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_templates FORCE ROW LEVEL SECURITY;

ALTER TABLE public.email_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_queue FORCE ROW LEVEL SECURITY;

ALTER TABLE public.email_suppressions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_suppressions FORCE ROW LEVEL SECURITY;

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications FORCE ROW LEVEL SECURITY;

ALTER TABLE public.external_api_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.external_api_cache FORCE ROW LEVEL SECURITY;

ALTER TABLE public.health_heartbeats ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.health_heartbeats FORCE ROW LEVEL SECURITY;

-- -----------------------------------------------------------------------------
-- 1. Core Auth, RBAC, Organizations & Brands
-- -----------------------------------------------------------------------------
CREATE POLICY organizations_select_scoped
  ON public.organizations FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR EXISTS (
      SELECT 1
        FROM public.brand_profiles bp
       WHERE bp.organization_id = organizations.id
         AND (select app_private.has_internal_brand_access(bp.id))
    )
  );

CREATE POLICY organizations_write_super_admin
  ON public.organizations FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY organizations_update_super_admin
  ON public.organizations FOR UPDATE TO authenticated
  USING ((select app_private.is_super_admin_aal2()))
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY brand_profiles_select_member
  ON public.brand_profiles FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_any_brand_membership(id))
  );

CREATE POLICY brand_profiles_insert_super_admin
  ON public.brand_profiles FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY brand_profiles_update_admin_aal2
  ON public.brand_profiles FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY user_profiles_select_self_or_admin
  ON public.user_profiles FOR SELECT TO authenticated
  USING (
    id = (select auth.uid())
    OR (select app_private.is_super_admin_aal2())
    OR EXISTS (
      SELECT 1
        FROM public.brand_memberships target_m
       WHERE target_m.user_id = user_profiles.id
         AND target_m.status = 'ACTIVE'
         AND (select app_private.has_aal2_brand_role(target_m.brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
    )
  );

CREATE POLICY user_profiles_update_self_or_super_admin
  ON public.user_profiles FOR UPDATE TO authenticated
  USING (
    id = (select auth.uid())
    OR (select app_private.is_super_admin_aal2())
  )
  WITH CHECK (
    (id = (select auth.uid()) AND is_super_admin = (SELECT up.is_super_admin FROM public.user_profiles up WHERE up.id = (select auth.uid())))
    OR (select app_private.is_super_admin_aal2())
  );

CREATE POLICY brand_memberships_select_scoped
  ON public.brand_memberships FOR SELECT TO authenticated
  USING (
    user_id = (select auth.uid())
    OR (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY brand_memberships_insert_admin_aal2
  ON public.brand_memberships FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY brand_memberships_update_admin_aal2
  ON public.brand_memberships FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

-- Invite tokens: strictly SUPER_ADMIN (aal2) or brand ADMIN_MASTER (aal2)
CREATE POLICY invite_tokens_select_admin_aal2
  ON public.invite_tokens FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (
      brand_profile_id IS NOT NULL
      AND (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
    )
  );

CREATE POLICY invite_tokens_insert_admin_aal2
  ON public.invite_tokens FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (
      brand_profile_id IS NOT NULL
      AND target_super_admin = false
      AND (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
    )
  );

CREATE POLICY invite_tokens_update_admin_aal2
  ON public.invite_tokens FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (
      brand_profile_id IS NOT NULL
      AND (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
    )
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (
      brand_profile_id IS NOT NULL
      AND target_super_admin = false
      AND (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
    )
  );

-- -----------------------------------------------------------------------------
-- 2. Immutable Audit Logs (append-only; read strictly aal2 admins)
-- -----------------------------------------------------------------------------
CREATE POLICY audit_logs_select_admin_aal2
  ON public.audit_logs FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (
      brand_profile_id IS NOT NULL
      AND (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
    )
  );

CREATE POLICY audit_logs_insert_authenticated
  ON public.audit_logs FOR INSERT TO authenticated
  WITH CHECK (
    actor_user_id IS NULL OR actor_user_id = (select auth.uid())
  );

-- -----------------------------------------------------------------------------
-- 3. Content, Series, Seasons, Episodes & Internal Agent Runs
-- -----------------------------------------------------------------------------
CREATE POLICY seasons_select_internal
  ON public.seasons FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY seasons_insert_internal
  ON public.seasons FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY seasons_update_internal
  ON public.seasons FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY episodes_select_internal
  ON public.episodes FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY episodes_insert_internal
  ON public.episodes FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY episodes_update_internal
  ON public.episodes FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

-- content_items: internal team directly; CLIENTE_PORTAL reads exclusively via masked RPC
CREATE POLICY content_items_select_internal
  ON public.content_items FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY content_items_insert_internal
  ON public.content_items FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY content_items_update_internal
  ON public.content_items FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_EDITORIAL', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

-- agent_runs: STRICTLY INTERNAL (prompts, tokens, internal costs, technical logs)
CREATE POLICY agent_runs_select_internal
  ON public.agent_runs FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY agent_runs_insert_internal
  ON public.agent_runs FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

-- -----------------------------------------------------------------------------
-- 4. Media Assets, Render Jobs, Schedules, LGPD, Integrations & Monthly Usage
-- -----------------------------------------------------------------------------
CREATE POLICY media_assets_select_internal
  ON public.media_assets FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY media_assets_insert_internal
  ON public.media_assets FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

-- render_jobs: STRICTLY INTERNAL (contains internal_cost_cents & technical_logs)
CREATE POLICY render_jobs_select_internal
  ON public.render_jobs FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY render_jobs_insert_internal
  ON public.render_jobs FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY render_jobs_update_internal
  ON public.render_jobs FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY publication_schedules_select_internal
  ON public.publication_schedules FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY publication_schedules_insert_internal
  ON public.publication_schedules FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY publication_schedules_update_internal
  ON public.publication_schedules FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_brand_role(brand_profile_id, ARRAY['EDITOR', 'APROVADOR_FINAL']::public.brand_role[]))
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY lgpd_consents_select_internal
  ON public.lgpd_consents FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY lgpd_consents_insert_admin_aal2
  ON public.lgpd_consents FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

-- brand_integrations: Meta/Drive/OneDrive vault refs & revocation REQUIRE aal2
CREATE POLICY brand_integrations_select_admin_aal2
  ON public.brand_integrations FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY brand_integrations_insert_admin_aal2
  ON public.brand_integrations FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

CREATE POLICY brand_integrations_update_admin_aal2
  ON public.brand_integrations FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER']::public.brand_role[]))
  );

-- brand_monthly_usage: strictly internal (Budget Cap monitoring)
CREATE POLICY brand_monthly_usage_select_internal
  ON public.brand_monthly_usage FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

-- -----------------------------------------------------------------------------
-- 5. Billing Tables — STRICTLY aal2 Finance/Admin/SuperAdmin
-- CLIENTE_PORTAL has ZERO direct SELECT (reads exclusively via masked RPCs)
-- -----------------------------------------------------------------------------
CREATE POLICY brand_pricing_rules_select_finance_aal2
  ON public.brand_pricing_rules FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY brand_pricing_rules_insert_finance_aal2
  ON public.brand_pricing_rules FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY brand_pricing_rules_update_finance_aal2
  ON public.brand_pricing_rules FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY billing_periods_select_finance_aal2
  ON public.billing_periods FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY billing_periods_insert_finance_aal2
  ON public.billing_periods FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY billing_periods_update_finance_aal2
  ON public.billing_periods FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY billing_items_select_finance_aal2
  ON public.billing_items FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY billing_items_insert_finance_aal2
  ON public.billing_items FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

CREATE POLICY billing_items_update_finance_aal2
  ON public.billing_items FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_aal2_brand_role(brand_profile_id, ARRAY['ADMIN_MASTER', 'FINANCEIRO']::public.brand_role[]))
  );

-- -----------------------------------------------------------------------------
-- 6. Email Hub — Strictly SUPER_ADMIN with MFA aal2
-- -----------------------------------------------------------------------------
CREATE POLICY email_domains_super_admin_select
  ON public.email_domains FOR SELECT TO authenticated
  USING ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_domains_super_admin_insert
  ON public.email_domains FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_domains_super_admin_update
  ON public.email_domains FOR UPDATE TO authenticated
  USING ((select app_private.is_super_admin_aal2()))
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_templates_super_admin_select
  ON public.email_templates FOR SELECT TO authenticated
  USING ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_templates_super_admin_insert
  ON public.email_templates FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_templates_super_admin_update
  ON public.email_templates FOR UPDATE TO authenticated
  USING ((select app_private.is_super_admin_aal2()))
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_queue_super_admin_select
  ON public.email_queue FOR SELECT TO authenticated
  USING ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_queue_super_admin_insert
  ON public.email_queue FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_queue_super_admin_update
  ON public.email_queue FOR UPDATE TO authenticated
  USING ((select app_private.is_super_admin_aal2()))
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_suppressions_super_admin_select
  ON public.email_suppressions FOR SELECT TO authenticated
  USING ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_suppressions_super_admin_insert
  ON public.email_suppressions FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY email_suppressions_super_admin_update
  ON public.email_suppressions FOR UPDATE TO authenticated
  USING ((select app_private.is_super_admin_aal2()))
  WITH CHECK ((select app_private.is_super_admin_aal2()));

-- -----------------------------------------------------------------------------
-- 7. Notifications (Bell), External API Cache & Health Heartbeats
-- -----------------------------------------------------------------------------
CREATE POLICY notifications_select_scoped
  ON public.notifications FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (
      (select app_private.has_internal_brand_access(brand_profile_id))
      AND (target_user_id IS NULL OR target_user_id = (select auth.uid()))
    )
    OR (
      client_visible = true
      AND (select app_private.has_brand_role(brand_profile_id, ARRAY['CLIENTE_PORTAL']::public.brand_role[]))
      AND (target_user_id IS NULL OR target_user_id = (select auth.uid()))
    )
  );

CREATE POLICY notifications_insert_internal
  ON public.notifications FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY notifications_update_mark_read
  ON public.notifications FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (
      (select app_private.has_internal_brand_access(brand_profile_id))
      AND (target_user_id IS NULL OR target_user_id = (select auth.uid()))
    )
    OR (
      client_visible = true
      AND (select app_private.has_brand_role(brand_profile_id, ARRAY['CLIENTE_PORTAL']::public.brand_role[]))
      AND (target_user_id IS NULL OR target_user_id = (select auth.uid()))
    )
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (
      (select app_private.has_internal_brand_access(brand_profile_id))
      AND (target_user_id IS NULL OR target_user_id = (select auth.uid()))
    )
    OR (
      client_visible = true
      AND (select app_private.has_brand_role(brand_profile_id, ARRAY['CLIENTE_PORTAL']::public.brand_role[]))
      AND (target_user_id IS NULL OR target_user_id = (select auth.uid()))
    )
  );

-- external_api_cache: readable by authenticated non-anonymous users (public Brazilian API data)
CREATE POLICY external_api_cache_select_authenticated
  ON public.external_api_cache FOR SELECT TO authenticated
  USING ((select auth.uid()) IS NOT NULL);

CREATE POLICY external_api_cache_write_super_admin
  ON public.external_api_cache FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

-- health_heartbeats: strictly SUPER_ADMIN (aal2)
CREATE POLICY health_heartbeats_super_admin_select
  ON public.health_heartbeats FOR SELECT TO authenticated
  USING ((select app_private.is_super_admin_aal2()));

CREATE POLICY health_heartbeats_super_admin_insert
  ON public.health_heartbeats FOR INSERT TO authenticated
  WITH CHECK ((select app_private.is_super_admin_aal2()));

CREATE POLICY health_heartbeats_super_admin_update
  ON public.health_heartbeats FOR UPDATE TO authenticated
  USING ((select app_private.is_super_admin_aal2()))
  WITH CHECK ((select app_private.is_super_admin_aal2()));
