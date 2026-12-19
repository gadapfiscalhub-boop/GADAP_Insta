-- =============================================================================
-- Migration 0002: Immutable Append-Only Audit Logs
-- GADAP Studio — Phase 1
-- =============================================================================

CREATE TABLE public.audit_logs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT now(),
  actor_user_id uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  actor_role text,
  brand_profile_id uuid REFERENCES public.brand_profiles(id) ON DELETE SET NULL,
  action text NOT NULL CHECK (char_length(trim(action)) > 0),
  resource_type text NOT NULL CHECK (char_length(trim(resource_type)) > 0),
  resource_id text,
  http_status integer CHECK (http_status IS NULL OR (http_status >= 100 AND http_status <= 599)),
  ip_address inet,
  user_agent text,
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX audit_logs_brand_created_idx
  ON public.audit_logs (brand_profile_id, created_at DESC);
CREATE INDEX audit_logs_actor_created_idx
  ON public.audit_logs (actor_user_id, created_at DESC);
CREATE INDEX audit_logs_action_created_idx
  ON public.audit_logs (action, created_at DESC);
CREATE INDEX audit_logs_forbidden_403_idx
  ON public.audit_logs (created_at DESC) WHERE http_status = 403;

-- Trigger blocking UPDATE and DELETE to guarantee append-only immutability
CREATE OR REPLACE FUNCTION app_private.prevent_audit_logs_mutation()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only and immutable (% forbidden)', TG_OP
    USING ERRCODE = '42501';
END;
$$;

REVOKE ALL ON FUNCTION app_private.prevent_audit_logs_mutation() FROM PUBLIC, anon;

CREATE TRIGGER trg_audit_logs_immutable
  BEFORE UPDATE OR DELETE ON public.audit_logs
  FOR EACH ROW
  EXECUTE FUNCTION app_private.prevent_audit_logs_mutation();

REVOKE UPDATE, DELETE, TRUNCATE ON public.audit_logs FROM PUBLIC, anon, authenticated;
