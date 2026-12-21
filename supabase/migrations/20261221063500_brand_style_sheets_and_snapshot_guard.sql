-- =============================================================================
-- Migration 0009: Brand Style Sheets & style_sheet_hash Snapshot Guard (Risk #14)
-- GADAP Studio — Phase 4
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Brand Style Sheets (STRICTLY INTERNAL — invisible to Client Portal)
-- -----------------------------------------------------------------------------
CREATE TABLE public.brand_style_sheets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  name text NOT NULL CHECK (char_length(trim(name)) > 0),
  version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
  style_sheet_json jsonb NOT NULL,
  style_sheet_hash text NOT NULL CHECK (char_length(style_sheet_hash) = 64 AND style_sheet_hash ~ '^[a-f0-9]{64}$'),
  reference_media_keys jsonb NOT NULL DEFAULT '[]'::jsonb,
  is_active boolean NOT NULL DEFAULT true,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX brand_style_sheets_brand_active_idx
  ON public.brand_style_sheets (brand_profile_id, is_active);

CREATE TRIGGER trg_brand_style_sheets_optimistic_version
  BEFORE UPDATE ON public.brand_style_sheets
  FOR EACH ROW
  EXECUTE FUNCTION app_private.enforce_optimistic_version();

-- RLS + least-privilege grants (strictly internal; anon & CLIENTE_PORTAL blocked)
ALTER TABLE public.brand_style_sheets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.brand_style_sheets FORCE ROW LEVEL SECURITY;

REVOKE ALL ON public.brand_style_sheets FROM PUBLIC, anon;
GRANT SELECT, INSERT, UPDATE ON public.brand_style_sheets TO authenticated;

CREATE POLICY brand_style_sheets_select_internal
  ON public.brand_style_sheets FOR SELECT TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY brand_style_sheets_insert_internal
  ON public.brand_style_sheets FOR INSERT TO authenticated
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

CREATE POLICY brand_style_sheets_update_internal
  ON public.brand_style_sheets FOR UPDATE TO authenticated
  USING (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  )
  WITH CHECK (
    (select app_private.is_super_admin_aal2())
    OR (select app_private.has_internal_brand_access(brand_profile_id))
  );

-- -----------------------------------------------------------------------------
-- Bind immutable style_sheet reference & hash onto content_items
-- -----------------------------------------------------------------------------
ALTER TABLE public.content_items
  ADD COLUMN IF NOT EXISTS style_sheet_id uuid REFERENCES public.brand_style_sheets(id) ON DELETE SET NULL;

ALTER TABLE public.content_items
  ADD COLUMN IF NOT EXISTS style_sheet_hash text
  CHECK (style_sheet_hash IS NULL OR (char_length(style_sheet_hash) = 64 AND style_sheet_hash ~ '^[a-f0-9]{64}$'));

CREATE INDEX IF NOT EXISTS content_items_style_sheet_id_idx
  ON public.content_items (style_sheet_id) WHERE style_sheet_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- Extend governance trigger so style_sheet changes post-approval invalidate
-- snapshot_hash and cascade PAUSED_ON_EDIT / CANCELLED render jobs
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.enforce_content_governance()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_strict_four_eyes boolean;
  v_editorial_changed boolean;
BEGIN
  -- 1. Optimistic concurrency check (Golden Rule #1)
  IF NEW.version < OLD.version THEN
    RAISE EXCEPTION 'optimistic concurrency conflict: expected version >= %, got %', OLD.version, NEW.version
      USING ERRCODE = '40001';
  END IF;
  IF NEW.version = OLD.version THEN
    NEW.version := OLD.version + 1;
  END IF;

  -- 2. Detect post-approval editorial OR style_sheet mutations and invalidate snapshot_hash
  v_editorial_changed := (
    NEW.title IS DISTINCT FROM OLD.title
    OR NEW.script_body IS DISTINCT FROM OLD.script_body
    OR NEW.caption_body IS DISTINCT FROM OLD.caption_body
    OR NEW.format IS DISTINCT FROM OLD.format
    OR NEW.crop_safe_zone_config IS DISTINCT FROM OLD.crop_safe_zone_config
    OR NEW.style_sheet_id IS DISTINCT FROM OLD.style_sheet_id
    OR NEW.style_sheet_hash IS DISTINCT FROM OLD.style_sheet_hash
  );

  IF v_editorial_changed AND (
    OLD.snapshot_hash IS NOT NULL
    OR OLD.status IN ('PENDING_EDITORIAL', 'PENDING_FINAL', 'PUBLISHED')
  ) THEN
    NEW.snapshot_hash := NULL;
    NEW.editorial_approved_by := NULL;
    NEW.editorial_approved_at := NULL;
    NEW.final_approved_by := NULL;
    NEW.final_approved_at := NULL;
    NEW.status := 'DRAFT';
    NEW.updated_at := now();
    RETURN NEW;
  END IF;

  -- 3. State transition guards for double approval
  IF NEW.status = 'PENDING_FINAL' THEN
    IF NEW.editorial_approved_by IS NULL OR NEW.snapshot_hash IS NULL THEN
      RAISE EXCEPTION 'PENDING_FINAL requires editorial approval and snapshot_hash'
        USING ERRCODE = '23514';
    END IF;
  END IF;

  -- 4. strict_four_eyes enforcement (two distinct approvers when enabled)
  IF NEW.final_approved_by IS NOT NULL THEN
    IF NEW.editorial_approved_by IS NULL OR NEW.snapshot_hash IS NULL THEN
      RAISE EXCEPTION 'final approval requires prior editorial approval and snapshot_hash'
        USING ERRCODE = '23514';
    END IF;

    SELECT bp.strict_four_eyes
      INTO v_strict_four_eyes
      FROM public.brand_profiles bp
     WHERE bp.id = NEW.brand_profile_id;

    IF COALESCE(v_strict_four_eyes, true) AND NEW.final_approved_by = NEW.editorial_approved_by THEN
      RAISE EXCEPTION 'strict_four_eyes violation: editorial and final approvers must be distinct users'
        USING ERRCODE = '23514';
    END IF;
  END IF;

  -- 5. PUBLISHED requires both approvals and valid snapshot_hash
  IF NEW.status = 'PUBLISHED' THEN
    IF NEW.editorial_approved_by IS NULL OR NEW.final_approved_by IS NULL OR NEW.snapshot_hash IS NULL THEN
      RAISE EXCEPTION 'PUBLISHED requires both editorial and final approvals plus snapshot_hash'
        USING ERRCODE = '23514';
    END IF;
  END IF;

  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.enforce_content_governance() FROM PUBLIC, anon;
