-- =============================================================================
-- Migration 0006: Email Hub, Notifications, External API Cache & Health Heartbeats
-- GADAP Studio — Phase 1
-- =============================================================================

CREATE TYPE public.email_audience AS ENUM (
  'INTERNAL',
  'CLIENT_PORTAL'
);

CREATE TYPE public.email_queue_status AS ENUM (
  'QUEUED',
  'SENT',
  'SUPPRESSED',
  'FAILED',
  'REDIRECTED_STAGING'
);

CREATE TYPE public.notification_category AS ENUM (
  'CRITICAL',
  'APPROVALS',
  'BILLING',
  'SERIES',
  'SYSTEM'
);

-- -----------------------------------------------------------------------------
-- Email Domains (metadata only — SMTP/OAuth2/API secrets live in env/vault)
-- -----------------------------------------------------------------------------
CREATE TABLE public.email_domains (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  domain_name text NOT NULL UNIQUE CHECK (char_length(trim(domain_name)) > 0),
  transport_driver text NOT NULL CHECK (transport_driver IN ('smtp_tls', 'microsoft_graph_oauth2', 'api_transactional')),
  spf_verified boolean NOT NULL DEFAULT false,
  dkim_verified boolean NOT NULL DEFAULT false,
  dmarc_verified boolean NOT NULL DEFAULT false,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_email_domains_updated_at
  BEFORE UPDATE ON public.email_domains
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Email Templates (segregated by audience: INTERNAL vs CLIENT_PORTAL)
-- -----------------------------------------------------------------------------
CREATE TABLE public.email_templates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  template_key text NOT NULL UNIQUE CHECK (char_length(trim(template_key)) > 0),
  audience public.email_audience NOT NULL,
  subject_template text NOT NULL,
  html_template text NOT NULL,
  text_template text NOT NULL,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_email_templates_updated_at
  BEFORE UPDATE ON public.email_templates
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Email Queue (idempotent, staging redirection audit, zero password storage)
-- -----------------------------------------------------------------------------
CREATE TABLE public.email_queue (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid REFERENCES public.brand_profiles(id) ON DELETE SET NULL,
  template_key text NOT NULL REFERENCES public.email_templates(template_key) ON DELETE RESTRICT,
  audience public.email_audience NOT NULL,
  intended_recipient text NOT NULL CHECK (position('@' in intended_recipient) > 1),
  actual_recipient text NOT NULL CHECK (position('@' in actual_recipient) > 1),
  redirected_to_staging boolean NOT NULL DEFAULT false,
  idempotency_key text NOT NULL UNIQUE CHECK (char_length(trim(idempotency_key)) > 0),
  status public.email_queue_status NOT NULL DEFAULT 'QUEUED',
  provider_message_id text,
  error_message text,
  sent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX email_queue_brand_profile_id_idx ON public.email_queue (brand_profile_id) WHERE brand_profile_id IS NOT NULL;
CREATE INDEX email_queue_status_created_idx ON public.email_queue (status, created_at ASC);
CREATE INDEX email_queue_template_key_idx ON public.email_queue (template_key);

CREATE TRIGGER trg_email_queue_updated_at
  BEFORE UPDATE ON public.email_queue
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Email Suppressions
-- -----------------------------------------------------------------------------
CREATE TABLE public.email_suppressions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text NOT NULL UNIQUE CHECK (position('@' in email) > 1),
  reason text NOT NULL CHECK (reason IN ('BOUNCE', 'COMPLAINT', 'OPT_OUT', 'ADMIN_BLOCK')),
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- Notifications / Bell (scoped to brand_profile_id; client_visible DEFAULT false)
-- -----------------------------------------------------------------------------
CREATE TABLE public.notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  target_user_id uuid REFERENCES public.user_profiles(id) ON DELETE CASCADE,
  category public.notification_category NOT NULL,
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  body text NOT NULL DEFAULT '',
  quick_action_url text,
  client_visible boolean NOT NULL DEFAULT false,
  read_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX notifications_brand_category_created_idx
  ON public.notifications (brand_profile_id, category, created_at DESC);
CREATE INDEX notifications_brand_client_visible_idx
  ON public.notifications (brand_profile_id, client_visible, created_at DESC);
CREATE INDEX notifications_target_user_idx
  ON public.notifications (target_user_id) WHERE target_user_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- External Free Public API Cache (BrasilAPI, OpenCEP, ViaCEP, IBGE)
-- -----------------------------------------------------------------------------
CREATE TABLE public.external_api_cache (
  cache_key text PRIMARY KEY,
  provider text NOT NULL CHECK (provider IN ('BRASILAPI', 'OPENCEP', 'VIACEP', 'IBGE')),
  payload jsonb NOT NULL,
  fetched_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  CHECK (expires_at > fetched_at)
);

CREATE INDEX external_api_cache_expires_at_idx ON public.external_api_cache (expires_at);

-- -----------------------------------------------------------------------------
-- Health Heartbeats (FFmpeg watchdog > 10 min, public API 3-failure alert)
-- -----------------------------------------------------------------------------
CREATE TABLE public.health_heartbeats (
  service_name text PRIMARY KEY,
  last_heartbeat_at timestamptz NOT NULL DEFAULT now(),
  consecutive_failures integer NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),
  last_error text,
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_health_heartbeats_updated_at
  BEFORE UPDATE ON public.health_heartbeats
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Masked Client Portal Notifications RPC
-- Returns ONLY client_visible = true notifications for active brand members
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.get_client_portal_notifications(p_brand_profile_id uuid)
RETURNS TABLE (
  id uuid,
  brand_profile_id uuid,
  category public.notification_category,
  title text,
  body text,
  quick_action_url text,
  read_at timestamptz,
  created_at timestamptz
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_uid uuid;
BEGIN
  v_uid := (select auth.uid());
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'authentication required' USING ERRCODE = '42501';
  END IF;

  IF NOT (
    EXISTS (
      SELECT 1 FROM public.brand_memberships m
       WHERE m.brand_profile_id = p_brand_profile_id
         AND m.user_id = v_uid
         AND m.status = 'ACTIVE'
    )
    OR EXISTS (
      SELECT 1 FROM public.user_profiles u
       WHERE u.id = v_uid
         AND u.is_super_admin = true
         AND u.status = 'ACTIVE'
    )
  ) THEN
    RAISE EXCEPTION 'access denied for brand profile' USING ERRCODE = '42501';
  END IF;

  RETURN QUERY
    SELECT n.id,
           n.brand_profile_id,
           n.category,
           n.title,
           n.body,
           n.quick_action_url,
           n.read_at,
           n.created_at
      FROM public.notifications n
     WHERE n.brand_profile_id = p_brand_profile_id
       AND n.client_visible = true
       AND (n.target_user_id IS NULL OR n.target_user_id = v_uid)
     ORDER BY n.created_at DESC;
END;
$$;

REVOKE ALL ON FUNCTION public.get_client_portal_notifications(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.get_client_portal_notifications(uuid) TO authenticated;
