-- =============================================================================
-- Migration 0008: Explicit Least-Privilege Grants for `authenticated`
-- GADAP Studio — Supabase Data API / RLS compatibility
--
-- Notes:
-- - `anon` remains strictly revoked on all public tables.
-- - `audit_logs` remains append-only (SELECT, INSERT only — never UPDATE/DELETE/TRUNCATE).
-- - All 26 public tables remain protected by ENABLE + FORCE ROW LEVEL SECURITY.
-- =============================================================================

GRANT USAGE ON SCHEMA public TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;

-- Append-only audit logs: SELECT + INSERT only
GRANT SELECT, INSERT ON public.audit_logs TO authenticated;
REVOKE UPDATE, DELETE, TRUNCATE ON public.audit_logs FROM PUBLIC, anon, authenticated;

-- Least-privilege table grants (rows remain strictly gated by FORCE RLS policies)
GRANT SELECT, INSERT, UPDATE ON
  public.organizations,
  public.brand_profiles,
  public.user_profiles,
  public.brand_memberships,
  public.invite_tokens,
  public.seasons,
  public.episodes,
  public.content_items,
  public.agent_runs,
  public.media_assets,
  public.render_jobs,
  public.publication_schedules,
  public.lgpd_consents,
  public.brand_integrations,
  public.brand_monthly_usage,
  public.brand_pricing_rules,
  public.billing_periods,
  public.billing_items,
  public.email_domains,
  public.email_templates,
  public.email_queue,
  public.email_suppressions,
  public.notifications,
  public.external_api_cache,
  public.health_heartbeats
TO authenticated;

GRANT DELETE ON public.email_suppressions TO authenticated;
