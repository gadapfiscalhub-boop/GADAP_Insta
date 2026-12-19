-- =============================================================================
-- Migration 0004: Media Assets, Render Jobs, Schedules, LGPD, Integrations & Budget Cap
-- GADAP Studio — Phase 1
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Enums
-- -----------------------------------------------------------------------------
CREATE TYPE public.retention_class AS ENUM (
  'PREVIEW_30D',
  'RAW_INPUT_90D_POST_PUB',
  'FINAL_PACKAGE_24M'
);

CREATE TYPE public.render_job_tier AS ENUM (
  'ECONOMY_540X960',
  'FINAL_PAID'
);

CREATE TYPE public.render_job_status AS ENUM (
  'QUEUED',
  'RUNNING',
  'COMPLETED',
  'CANCELLED',
  'FAILED'
);

CREATE TYPE public.schedule_status AS ENUM (
  'SCHEDULED',
  'PUBLISHING',
  'PUBLISHED',
  'PAUSED_ON_EDIT',
  'FAILED_FALLBACK',
  'CANCELLED'
);

CREATE TYPE public.integration_provider AS ENUM (
  'META_GRAPH',
  'GOOGLE_DRIVE',
  'ONEDRIVE'
);

-- -----------------------------------------------------------------------------
-- Timezone helpers (Golden Rule #7: UTC -> brand local date/month)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.brand_local_date(p_utc timestamptz, p_timezone text)
RETURNS date
LANGUAGE sql
IMMUTABLE
SET search_path = ''
AS $$
  SELECT (p_utc AT TIME ZONE p_timezone)::date;
$$;

CREATE OR REPLACE FUNCTION public.brand_local_month(p_utc timestamptz, p_timezone text)
RETURNS date
LANGUAGE sql
IMMUTABLE
SET search_path = ''
AS $$
  SELECT date_trunc('month', (p_utc AT TIME ZONE p_timezone))::date;
$$;

REVOKE ALL ON FUNCTION public.brand_local_date(timestamptz, text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.brand_local_month(timestamptz, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.brand_local_date(timestamptz, text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.brand_local_month(timestamptz, text) TO authenticated;

-- -----------------------------------------------------------------------------
-- Media Assets (real validated metadata + R2 retention class + public manifest)
-- -----------------------------------------------------------------------------
CREATE TABLE public.media_assets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  content_item_id uuid REFERENCES public.content_items(id) ON DELETE SET NULL,
  r2_key text NOT NULL UNIQUE CHECK (char_length(trim(r2_key)) > 0),
  retention_class public.retention_class NOT NULL,
  expires_at timestamptz,
  detected_mime text NOT NULL CHECK (char_length(trim(detected_mime)) > 0),
  file_size_bytes bigint NOT NULL CHECK (file_size_bytes > 0),
  duration_seconds numeric(10, 3) CHECK (duration_seconds IS NULL OR duration_seconds >= 0),
  codec text,
  width integer CHECK (width IS NULL OR width > 0),
  height integer CHECK (height IS NULL OR height > 0),
  sha256_checksum text NOT NULL CHECK (char_length(sha256_checksum) = 64 AND sha256_checksum ~ '^[a-f0-9]{64}$'),
  public_manifest jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX media_assets_brand_profile_id_idx ON public.media_assets (brand_profile_id);
CREATE INDEX media_assets_content_item_id_idx ON public.media_assets (content_item_id) WHERE content_item_id IS NOT NULL;
CREATE INDEX media_assets_retention_expires_idx ON public.media_assets (retention_class, expires_at) WHERE expires_at IS NOT NULL;

-- -----------------------------------------------------------------------------
-- Render Jobs (economy 540x960 gate, zombie guard, real cancellation)
-- -----------------------------------------------------------------------------
CREATE TABLE public.render_jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  content_item_id uuid NOT NULL REFERENCES public.content_items(id) ON DELETE CASCADE,
  job_tier public.render_job_tier NOT NULL,
  snapshot_hash text CHECK (snapshot_hash IS NULL OR (char_length(snapshot_hash) = 64 AND snapshot_hash ~ '^[a-f0-9]{64}$')),
  content_version integer NOT NULL CHECK (content_version >= 1),
  status public.render_job_status NOT NULL DEFAULT 'QUEUED',
  cancel_reason text,
  cancelled_at timestamptz,
  output_media_asset_id uuid REFERENCES public.media_assets(id) ON DELETE SET NULL,
  internal_cost_cents integer NOT NULL DEFAULT 0 CHECK (internal_cost_cents >= 0),
  technical_logs text,
  requested_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX render_jobs_brand_status_idx ON public.render_jobs (brand_profile_id, status);
CREATE INDEX render_jobs_content_status_idx ON public.render_jobs (content_item_id, status);
CREATE INDEX render_jobs_output_media_idx ON public.render_jobs (output_media_asset_id) WHERE output_media_asset_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- Publication Schedules (UTC storage, idempotent Meta dispatch, 30-min .ZIP fallback)
-- -----------------------------------------------------------------------------
CREATE TABLE public.publication_schedules (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  content_item_id uuid NOT NULL REFERENCES public.content_items(id) ON DELETE CASCADE,
  scheduled_at_utc timestamptz NOT NULL,
  status public.schedule_status NOT NULL DEFAULT 'SCHEDULED',
  idempotency_key text NOT NULL UNIQUE CHECK (char_length(trim(idempotency_key)) > 0),
  snapshot_hash text NOT NULL CHECK (char_length(snapshot_hash) = 64 AND snapshot_hash ~ '^[a-f0-9]{64}$'),
  first_failed_at timestamptz,
  last_error_code text,
  fallback_zip_asset_id uuid REFERENCES public.media_assets(id) ON DELETE SET NULL,
  published_external_id text,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX publication_schedules_brand_utc_idx
  ON public.publication_schedules (brand_profile_id, scheduled_at_utc);
CREATE INDEX publication_schedules_content_status_idx
  ON public.publication_schedules (content_item_id, status);
CREATE INDEX publication_schedules_due_idx
  ON public.publication_schedules (scheduled_at_utc) WHERE status = 'SCHEDULED';
CREATE INDEX publication_schedules_fallback_zip_idx
  ON public.publication_schedules (fallback_zip_asset_id) WHERE fallback_zip_asset_id IS NOT NULL;

CREATE TRIGGER trg_publication_schedules_updated_at
  BEFORE UPDATE ON public.publication_schedules
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- LGPD Consents (image/voice mandatory consent with timestamp, IP & responsible)
-- -----------------------------------------------------------------------------
CREATE TABLE public.lgpd_consents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  consent_type text NOT NULL CHECK (consent_type IN ('IMAGE', 'VOICE', 'IMAGE_AND_VOICE')),
  accepted_at timestamptz NOT NULL DEFAULT now(),
  ip_address inet NOT NULL,
  responsible_name text NOT NULL CHECK (char_length(trim(responsible_name)) > 0),
  responsible_user_id uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  terms_version text NOT NULL CHECK (char_length(trim(terms_version)) > 0),
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX lgpd_consents_brand_active_idx
  ON public.lgpd_consents (brand_profile_id, consent_type) WHERE revoked_at IS NULL;
CREATE INDEX lgpd_consents_responsible_user_idx
  ON public.lgpd_consents (responsible_user_id) WHERE responsible_user_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- Brand Integrations (vault secret refs only; Drive/OneDrive strictly READ_ONLY)
-- -----------------------------------------------------------------------------
CREATE TABLE public.brand_integrations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  provider public.integration_provider NOT NULL,
  vault_secret_ref text,
  access_mode text NOT NULL CHECK (access_mode IN ('READ_ONLY', 'PUBLISH')),
  scoped_folder_id text,
  token_expires_at timestamptz,
  status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'EXPIRED', 'REVOKED')),
  revoked_at timestamptz,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, provider),
  CHECK (
    provider = 'META_GRAPH'
    OR access_mode = 'READ_ONLY'
  )
);

CREATE INDEX brand_integrations_brand_status_idx ON public.brand_integrations (brand_profile_id, status);
CREATE INDEX brand_integrations_expiring_idx
  ON public.brand_integrations (token_expires_at) WHERE status = 'ACTIVE' AND token_expires_at IS NOT NULL;

CREATE TRIGGER trg_brand_integrations_updated_at
  BEFORE UPDATE ON public.brand_integrations
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Brand Monthly Usage (atomic Budget Cap tracking — Golden Rule #4)
-- -----------------------------------------------------------------------------
CREATE TABLE public.brand_monthly_usage (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  usage_month date NOT NULL CHECK (extract(day FROM usage_month) = 1),
  paid_renders_count integer NOT NULL DEFAULT 0 CHECK (paid_renders_count >= 0),
  revisions_count integer NOT NULL DEFAULT 0 CHECK (revisions_count >= 0),
  alerted_80_at timestamptz,
  alerted_100_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, usage_month)
);

CREATE INDEX brand_monthly_usage_brand_month_idx
  ON public.brand_monthly_usage (brand_profile_id, usage_month DESC);

CREATE TRIGGER trg_brand_monthly_usage_updated_at
  BEFORE UPDATE ON public.brand_monthly_usage
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Trigger: Render Job Lifecycle (economy gate before Approval 1 + zombie guard)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.guard_render_job_lifecycle()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_item_version integer;
  v_item_snapshot text;
  v_item_editorial_by uuid;
BEGIN
  SELECT c.version, c.snapshot_hash, c.editorial_approved_by
    INTO v_item_version, v_item_snapshot, v_item_editorial_by
    FROM public.content_items c
   WHERE c.id = NEW.content_item_id;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'content item not found for render job' USING ERRCODE = '23503';
  END IF;

  IF TG_OP = 'INSERT' THEN
    -- Economy 540x960 rule: block paid/final render before Editorial Approval 1
    IF NEW.job_tier = 'FINAL_PAID' AND v_item_editorial_by IS NULL THEN
      RAISE EXCEPTION 'FINAL_PAID render requires prior editorial approval (use ECONOMY_540X960 preview)'
        USING ERRCODE = '23514';
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
  END IF;

  -- UPDATE path: zombie job protection (Golden Rule #2)
  IF NEW.status = 'COMPLETED' THEN
    IF OLD.status = 'CANCELLED' THEN
      RAISE EXCEPTION 'zombie job rejected: cancelled job cannot transition to COMPLETED'
        USING ERRCODE = '40001';
    END IF;
    IF v_item_version <> NEW.content_version THEN
      RAISE EXCEPTION 'zombie job rejected: content version changed (% != %)', v_item_version, NEW.content_version
        USING ERRCODE = '40001';
    END IF;
    IF NEW.snapshot_hash IS NOT NULL AND v_item_snapshot IS DISTINCT FROM NEW.snapshot_hash THEN
      RAISE EXCEPTION 'zombie job rejected: snapshot_hash invalidated'
        USING ERRCODE = '40001';
    END IF;
    IF NEW.completed_at IS NULL THEN
      NEW.completed_at := now();
    END IF;
  END IF;

  IF NEW.status = 'CANCELLED' AND OLD.status <> 'CANCELLED' AND NEW.cancelled_at IS NULL THEN
    NEW.cancelled_at := now();
  END IF;

  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.guard_render_job_lifecycle() FROM PUBLIC, anon;

CREATE TRIGGER trg_render_jobs_lifecycle
  BEFORE INSERT OR UPDATE ON public.render_jobs
  FOR EACH ROW
  EXECUTE FUNCTION app_private.guard_render_job_lifecycle();

-- -----------------------------------------------------------------------------
-- Trigger: Publication Schedules require double approval & matching snapshot_hash
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.guard_schedule_approvals()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_editorial_by uuid;
  v_final_by uuid;
  v_snapshot text;
BEGIN
  IF NEW.status = 'SCHEDULED' THEN
    SELECT c.editorial_approved_by, c.final_approved_by, c.snapshot_hash
      INTO v_editorial_by, v_final_by, v_snapshot
      FROM public.content_items c
     WHERE c.id = NEW.content_item_id;

    IF v_editorial_by IS NULL OR v_final_by IS NULL OR v_snapshot IS NULL THEN
      RAISE EXCEPTION 'scheduling requires both editorial and final approvals'
        USING ERRCODE = '23514';
    END IF;

    IF NEW.snapshot_hash IS DISTINCT FROM v_snapshot THEN
      RAISE EXCEPTION 'schedule snapshot_hash does not match approved content snapshot'
        USING ERRCODE = '23514';
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.guard_schedule_approvals() FROM PUBLIC, anon;

CREATE TRIGGER trg_publication_schedules_approvals
  BEFORE INSERT ON public.publication_schedules
  FOR EACH ROW
  EXECUTE FUNCTION app_private.guard_schedule_approvals();

-- -----------------------------------------------------------------------------
-- Trigger: Cascade invalidation -> PAUSED_ON_EDIT schedules + CANCELLED render jobs
-- (Golden Rule #3)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.cascade_content_invalidation()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  IF (OLD.snapshot_hash IS NOT NULL AND NEW.snapshot_hash IS NULL)
     OR (NOT OLD.is_archived AND NEW.is_archived) THEN
    UPDATE public.publication_schedules
       SET status = 'PAUSED_ON_EDIT',
           updated_at = now()
     WHERE content_item_id = NEW.id
       AND status IN ('SCHEDULED', 'PUBLISHING');

    UPDATE public.render_jobs
       SET status = 'CANCELLED',
           cancel_reason = 'CONTENT_EDITED_OR_ARCHIVED',
           cancelled_at = now(),
           updated_at = now()
     WHERE content_item_id = NEW.id
       AND status IN ('QUEUED', 'RUNNING');
  END IF;
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.cascade_content_invalidation() FROM PUBLIC, anon;

CREATE TRIGGER trg_content_items_cascade_invalidation
  AFTER UPDATE ON public.content_items
  FOR EACH ROW
  EXECUTE FUNCTION app_private.cascade_content_invalidation();

-- -----------------------------------------------------------------------------
-- Atomic Budget Cap consumption RPC (Golden Rules #4 & #7: SELECT ... FOR UPDATE)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.consume_brand_budget_cap(
  p_brand_profile_id uuid,
  p_kind text,
  p_event_utc timestamptz DEFAULT now()
)
RETURNS TABLE (
  allowed boolean,
  usage_month date,
  current_count integer,
  cap_limit integer,
  usage_pct numeric,
  threshold_crossed text
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_uid uuid;
  v_tz text;
  v_month date;
  v_render_cap integer;
  v_rev_cap integer;
  v_usage public.brand_monthly_usage%ROWTYPE;
  v_next_count integer;
  v_limit integer;
  v_pct numeric;
  v_threshold text := 'NONE';
BEGIN
  v_uid := (select auth.uid());
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'authentication required' USING ERRCODE = '42501';
  END IF;

  IF p_kind NOT IN ('PAID_RENDER', 'REVISION') THEN
    RAISE EXCEPTION 'invalid budget kind: %', p_kind USING ERRCODE = '22023';
  END IF;

  IF NOT (
    EXISTS (
      SELECT 1 FROM public.brand_memberships m
       WHERE m.brand_profile_id = p_brand_profile_id
         AND m.user_id = v_uid
         AND m.status = 'ACTIVE'
         AND m.role <> 'CLIENTE_PORTAL'
    )
    OR EXISTS (
      SELECT 1 FROM public.user_profiles u
       WHERE u.id = v_uid
         AND u.is_super_admin = true
         AND u.status = 'ACTIVE'
    )
  ) THEN
    RAISE EXCEPTION 'access denied for brand budget operation' USING ERRCODE = '42501';
  END IF;

  SELECT bp.timezone, bp.monthly_render_cap, bp.monthly_revision_cap
    INTO v_tz, v_render_cap, v_rev_cap
    FROM public.brand_profiles bp
   WHERE bp.id = p_brand_profile_id;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'brand profile not found' USING ERRCODE = 'P0002';
  END IF;

  v_month := public.brand_local_month(p_event_utc, v_tz);

  INSERT INTO public.brand_monthly_usage (brand_profile_id, usage_month)
  VALUES (p_brand_profile_id, v_month)
  ON CONFLICT (brand_profile_id, usage_month) DO NOTHING;

  SELECT *
    INTO v_usage
    FROM public.brand_monthly_usage u
   WHERE u.brand_profile_id = p_brand_profile_id
     AND u.usage_month = v_month
   FOR UPDATE;

  IF p_kind = 'PAID_RENDER' THEN
    v_limit := v_render_cap;
    v_next_count := v_usage.paid_renders_count + 1;
  ELSE
    v_limit := v_rev_cap;
    v_next_count := v_usage.revisions_count + 1;
  END IF;

  IF v_limit = 0 OR v_next_count > v_limit THEN
    RETURN QUERY SELECT
      false,
      v_month,
      CASE WHEN p_kind = 'PAID_RENDER' THEN v_usage.paid_renders_count ELSE v_usage.revisions_count END,
      v_limit,
      100.0::numeric,
      '100%'::text;
    RETURN;
  END IF;

  v_pct := round((v_next_count::numeric / v_limit::numeric) * 100, 2);

  IF v_pct >= 100 THEN
    v_threshold := '100%';
  ELSIF v_pct >= 80 AND v_usage.alerted_80_at IS NULL THEN
    v_threshold := '80%';
  END IF;

  UPDATE public.brand_monthly_usage u
     SET paid_renders_count = CASE WHEN p_kind = 'PAID_RENDER' THEN v_next_count ELSE u.paid_renders_count END,
         revisions_count = CASE WHEN p_kind = 'REVISION' THEN v_next_count ELSE u.revisions_count END,
         alerted_80_at = CASE WHEN v_pct >= 80 AND u.alerted_80_at IS NULL THEN now() ELSE u.alerted_80_at END,
         alerted_100_at = CASE WHEN v_pct >= 100 AND u.alerted_100_at IS NULL THEN now() ELSE u.alerted_100_at END,
         updated_at = now()
   WHERE u.id = v_usage.id;

  RETURN QUERY SELECT true, v_month, v_next_count, v_limit, v_pct, v_threshold;
END;
$$;

REVOKE ALL ON FUNCTION public.consume_brand_budget_cap(uuid, text, timestamptz) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.consume_brand_budget_cap(uuid, text, timestamptz) TO authenticated;
