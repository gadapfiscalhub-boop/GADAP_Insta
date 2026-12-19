-- =============================================================================
-- Migration 0005: Billing Snapshots, Anti-Duplicity & Masked Client Portal RPCs
-- GADAP Studio — Phase 1
-- =============================================================================

CREATE TYPE public.billing_period_status AS ENUM (
  'ESTIMATED',
  'CONSOLIDATED'
);

-- -----------------------------------------------------------------------------
-- Brand Pricing Rules (changes never recalculate consolidated billing periods)
-- -----------------------------------------------------------------------------
CREATE TABLE public.brand_pricing_rules (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  format public.content_format NOT NULL,
  unit_price_cents integer NOT NULL CHECK (unit_price_cents >= 0),
  effective_from date NOT NULL,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, format, effective_from)
);

CREATE INDEX brand_pricing_rules_brand_format_idx
  ON public.brand_pricing_rules (brand_profile_id, format, effective_from DESC);

CREATE TRIGGER trg_brand_pricing_rules_updated_at
  BEFORE UPDATE ON public.brand_pricing_rules
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Billing Periods (ESTIMATED -> CONSOLIDATED; anti-duplicity UNIQUE per month)
-- -----------------------------------------------------------------------------
CREATE TABLE public.billing_periods (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE RESTRICT,
  billing_month date NOT NULL CHECK (extract(day FROM billing_month) = 1),
  status public.billing_period_status NOT NULL DEFAULT 'ESTIMATED',
  closed_at timestamptz,
  closed_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  total_client_price_cents bigint NOT NULL DEFAULT 0 CHECK (total_client_price_cents >= 0),
  total_internal_cost_cents bigint NOT NULL DEFAULT 0 CHECK (total_internal_cost_cents >= 0),
  total_token_cost_cents bigint NOT NULL DEFAULT 0 CHECK (total_token_cost_cents >= 0),
  total_margin_cents bigint NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, billing_month),
  CHECK (status <> 'CONSOLIDATED' OR closed_at IS NOT NULL)
);

CREATE INDEX billing_periods_brand_month_idx
  ON public.billing_periods (brand_profile_id, billing_month DESC);

CREATE TRIGGER trg_billing_periods_updated_at
  BEFORE UPDATE ON public.billing_periods
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Billing Items (frozen price/cost snapshot + anti-duplicity per item/month)
-- -----------------------------------------------------------------------------
CREATE TABLE public.billing_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  billing_period_id uuid NOT NULL REFERENCES public.billing_periods(id) ON DELETE RESTRICT,
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE RESTRICT,
  billing_month date NOT NULL CHECK (extract(day FROM billing_month) = 1),
  content_item_id uuid NOT NULL REFERENCES public.content_items(id) ON DELETE RESTRICT,
  series_id uuid REFERENCES public.seasons(id) ON DELETE SET NULL,
  item_title text NOT NULL CHECK (char_length(trim(item_title)) > 0),
  item_format public.content_format NOT NULL,
  unit_price_cents integer NOT NULL CHECK (unit_price_cents >= 0),
  internal_cost_cents integer NOT NULL DEFAULT 0 CHECK (internal_cost_cents >= 0),
  token_cost_cents integer NOT NULL DEFAULT 0 CHECK (token_cost_cents >= 0),
  margin_cents integer GENERATED ALWAYS AS (unit_price_cents - internal_cost_cents - token_cost_cents) STORED,
  frozen_snapshot jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, billing_month, content_item_id)
);

CREATE INDEX billing_items_period_id_idx ON public.billing_items (billing_period_id);
CREATE INDEX billing_items_brand_month_idx ON public.billing_items (brand_profile_id, billing_month DESC);
CREATE INDEX billing_items_series_id_idx ON public.billing_items (series_id) WHERE series_id IS NOT NULL;
CREATE INDEX billing_items_content_item_id_idx ON public.billing_items (content_item_id);

-- -----------------------------------------------------------------------------
-- Immutability Triggers on CONSOLIDATED Billing Periods & Items (Golden Rule #5)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.prevent_consolidated_period_mutation()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
  IF OLD.status = 'CONSOLIDATED' THEN
    RAISE EXCEPTION 'consolidated billing period is immutable (% forbidden)', TG_OP
      USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.prevent_consolidated_period_mutation() FROM PUBLIC, anon;

CREATE TRIGGER trg_billing_periods_immutable
  BEFORE UPDATE OR DELETE ON public.billing_periods
  FOR EACH ROW
  EXECUTE FUNCTION app_private.prevent_consolidated_period_mutation();

CREATE OR REPLACE FUNCTION app_private.prevent_consolidated_item_mutation()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_period_id uuid;
  v_status public.billing_period_status;
BEGIN
  v_period_id := CASE WHEN TG_OP = 'DELETE' THEN OLD.billing_period_id ELSE NEW.billing_period_id END;

  SELECT bp.status
    INTO v_status
    FROM public.billing_periods bp
   WHERE bp.id = v_period_id;

  IF v_status = 'CONSOLIDATED' THEN
    RAISE EXCEPTION 'billing items inside a CONSOLIDATED period are immutable (% forbidden)', TG_OP
      USING ERRCODE = '42501';
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.prevent_consolidated_item_mutation() FROM PUBLIC, anon;

CREATE TRIGGER trg_billing_items_immutable
  BEFORE INSERT OR UPDATE OR DELETE ON public.billing_items
  FOR EACH ROW
  EXECUTE FUNCTION app_private.prevent_consolidated_item_mutation();

-- -----------------------------------------------------------------------------
-- Masked Client Portal RPCs (SECURITY DEFINER + search_path = '' + explicit checks)
-- Zero exposure of internal_cost_cents, token_cost_cents, margin_cents, prompts or logs
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.get_client_portal_billing_periods(p_brand_profile_id uuid)
RETURNS TABLE (
  id uuid,
  brand_profile_id uuid,
  billing_month date,
  status public.billing_period_status,
  closed_at timestamptz,
  total_client_price_cents bigint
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
    SELECT bp.id,
           bp.brand_profile_id,
           bp.billing_month,
           bp.status,
           bp.closed_at,
           bp.total_client_price_cents
      FROM public.billing_periods bp
     WHERE bp.brand_profile_id = p_brand_profile_id
     ORDER BY bp.billing_month DESC;
END;
$$;

REVOKE ALL ON FUNCTION public.get_client_portal_billing_periods(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.get_client_portal_billing_periods(uuid) TO authenticated;

CREATE OR REPLACE FUNCTION public.get_client_portal_billing_items(
  p_brand_profile_id uuid,
  p_billing_month date
)
RETURNS TABLE (
  id uuid,
  billing_period_id uuid,
  brand_profile_id uuid,
  billing_month date,
  content_item_id uuid,
  series_id uuid,
  item_title text,
  item_format public.content_format,
  unit_price_cents integer,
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
    SELECT bi.id,
           bi.billing_period_id,
           bi.brand_profile_id,
           bi.billing_month,
           bi.content_item_id,
           bi.series_id,
           bi.item_title,
           bi.item_format,
           bi.unit_price_cents,
           bi.created_at
      FROM public.billing_items bi
     WHERE bi.brand_profile_id = p_brand_profile_id
       AND bi.billing_month = p_billing_month
     ORDER BY bi.series_id NULLS LAST, bi.created_at ASC;
END;
$$;

REVOKE ALL ON FUNCTION public.get_client_portal_billing_items(uuid, date) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.get_client_portal_billing_items(uuid, date) TO authenticated;

CREATE OR REPLACE FUNCTION public.get_client_portal_content_items(p_brand_profile_id uuid)
RETURNS TABLE (
  id uuid,
  brand_profile_id uuid,
  season_id uuid,
  episode_id uuid,
  format public.content_format,
  title text,
  caption_body text,
  status public.content_status,
  version integer,
  editorial_approved_at timestamptz,
  final_approved_at timestamptz,
  published_at timestamptz,
  updated_at timestamptz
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
    SELECT c.id,
           c.brand_profile_id,
           c.season_id,
           c.episode_id,
           c.format,
           c.title,
           c.caption_body,
           c.status,
           c.version,
           c.editorial_approved_at,
           c.final_approved_at,
           c.published_at,
           c.updated_at
      FROM public.content_items c
     WHERE c.brand_profile_id = p_brand_profile_id
       AND c.is_archived = false
     ORDER BY c.updated_at DESC;
END;
$$;

REVOKE ALL ON FUNCTION public.get_client_portal_content_items(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.get_client_portal_content_items(uuid) TO authenticated;
