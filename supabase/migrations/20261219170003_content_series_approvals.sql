-- =============================================================================
-- Migration 0003: Content, Series, Seasons, Episodes, Double Approval & Agents
-- GADAP Studio — Phase 1
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Enums
-- -----------------------------------------------------------------------------
CREATE TYPE public.content_format AS ENUM (
  'REEL',
  'CAROUSEL',
  'IMAGE',
  'STORY'
);

CREATE TYPE public.content_status AS ENUM (
  'DRAFT',
  'PENDING_EDITORIAL',
  'PENDING_FINAL',
  'PUBLISHED',
  'REJECTED',
  'PAUSED_ON_EDIT',
  'FAILED_FALLBACK'
);

-- -----------------------------------------------------------------------------
-- Optimistic concurrency helper for seasons/episodes
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.enforce_optimistic_version()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
  IF NEW.version < OLD.version THEN
    RAISE EXCEPTION 'optimistic concurrency conflict: expected version >= %, got %', OLD.version, NEW.version
      USING ERRCODE = '40001';
  END IF;
  IF NEW.version = OLD.version THEN
    NEW.version := OLD.version + 1;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.enforce_optimistic_version() FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- Seasons (series bible & anchored visual references)
-- -----------------------------------------------------------------------------
CREATE TABLE public.seasons (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  season_number integer NOT NULL DEFAULT 1 CHECK (season_number >= 1),
  bible_markdown text NOT NULL DEFAULT '',
  anchored_visual_refs jsonb NOT NULL DEFAULT '[]'::jsonb,
  status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'COMPLETED', 'ARCHIVED')),
  version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, season_number, title)
);

CREATE INDEX seasons_brand_profile_id_idx ON public.seasons (brand_profile_id);
CREATE INDEX seasons_created_by_idx ON public.seasons (created_by) WHERE created_by IS NOT NULL;

CREATE TRIGGER trg_seasons_optimistic_version
  BEFORE UPDATE ON public.seasons
  FOR EACH ROW
  EXECUTE FUNCTION app_private.enforce_optimistic_version();

-- -----------------------------------------------------------------------------
-- Episodes (recap, cliffhanger, controlled alert & chained scheduling)
-- -----------------------------------------------------------------------------
CREATE TABLE public.episodes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  season_id uuid NOT NULL REFERENCES public.seasons(id) ON DELETE CASCADE,
  episode_number integer NOT NULL CHECK (episode_number >= 1),
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  recap_text text NOT NULL DEFAULT '',
  cliffhanger_text text NOT NULL DEFAULT '',
  next_episode_alert_active boolean NOT NULL DEFAULT false,
  next_episode_alert_reason text,
  chained_publish_order integer NOT NULL DEFAULT 1 CHECK (chained_publish_order >= 1),
  version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (season_id, episode_number)
);

CREATE INDEX episodes_brand_profile_id_idx ON public.episodes (brand_profile_id);
CREATE INDEX episodes_season_order_idx ON public.episodes (season_id, chained_publish_order);

CREATE TRIGGER trg_episodes_optimistic_version
  BEFORE UPDATE ON public.episodes
  FOR EACH ROW
  EXECUTE FUNCTION app_private.enforce_optimistic_version();

-- -----------------------------------------------------------------------------
-- Content Items (official state machine, double approval, snapshot_hash)
-- -----------------------------------------------------------------------------
CREATE TABLE public.content_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  season_id uuid REFERENCES public.seasons(id) ON DELETE SET NULL,
  episode_id uuid REFERENCES public.episodes(id) ON DELETE SET NULL,
  format public.content_format NOT NULL,
  title text NOT NULL CHECK (char_length(trim(title)) > 0),
  script_body text NOT NULL DEFAULT '',
  caption_body text NOT NULL DEFAULT '',
  crop_safe_zone_config jsonb NOT NULL DEFAULT '{}'::jsonb,
  status public.content_status NOT NULL DEFAULT 'DRAFT',
  version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
  snapshot_hash text CHECK (snapshot_hash IS NULL OR (char_length(snapshot_hash) = 64 AND snapshot_hash ~ '^[a-f0-9]{64}$')),
  editorial_approved_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  editorial_approved_at timestamptz,
  final_approved_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  final_approved_at timestamptz,
  published_at timestamptz,
  requires_voice_or_image_consent boolean NOT NULL DEFAULT false,
  is_archived boolean NOT NULL DEFAULT false,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (
    status <> 'PUBLISHED'
    OR (
      snapshot_hash IS NOT NULL
      AND editorial_approved_by IS NOT NULL
      AND final_approved_by IS NOT NULL
    )
  )
);

CREATE INDEX content_items_brand_status_idx ON public.content_items (brand_profile_id, status);
CREATE INDEX content_items_brand_updated_idx ON public.content_items (brand_profile_id, updated_at DESC);
CREATE INDEX content_items_season_id_idx ON public.content_items (season_id) WHERE season_id IS NOT NULL;
CREATE INDEX content_items_episode_id_idx ON public.content_items (episode_id) WHERE episode_id IS NOT NULL;
CREATE INDEX content_items_editorial_approver_idx ON public.content_items (editorial_approved_by) WHERE editorial_approved_by IS NOT NULL;
CREATE INDEX content_items_final_approver_idx ON public.content_items (final_approved_by) WHERE final_approved_by IS NOT NULL;
CREATE INDEX content_items_created_by_idx ON public.content_items (created_by) WHERE created_by IS NOT NULL;

-- -----------------------------------------------------------------------------
-- Trigger: enforce optimistic version, double approval, strict_four_eyes,
-- and post-approval snapshot invalidation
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

  -- 2. Detect post-approval editorial mutations and invalidate snapshot_hash
  v_editorial_changed := (
    NEW.title IS DISTINCT FROM OLD.title
    OR NEW.script_body IS DISTINCT FROM OLD.script_body
    OR NEW.caption_body IS DISTINCT FROM OLD.caption_body
    OR NEW.format IS DISTINCT FROM OLD.format
    OR NEW.crop_safe_zone_config IS DISTINCT FROM OLD.crop_safe_zone_config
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

CREATE TRIGGER trg_content_items_governance
  BEFORE UPDATE ON public.content_items
  FOR EACH ROW
  EXECUTE FUNCTION app_private.enforce_content_governance();

-- -----------------------------------------------------------------------------
-- Agent & Automated QA Runs (STRICTLY INTERNAL — never exposed to Client Portal)
-- -----------------------------------------------------------------------------
CREATE TABLE public.agent_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  content_item_id uuid NOT NULL REFERENCES public.content_items(id) ON DELETE CASCADE,
  agent_code text NOT NULL CHECK (agent_code IN ('AG-01', 'AG-02', 'AG-03', 'AG-04', 'QA-02', 'QA-03')),
  prompt_text text NOT NULL DEFAULT '',
  output_payload jsonb NOT NULL DEFAULT '{}'::jsonb,
  qa_passed boolean,
  token_input_count integer NOT NULL DEFAULT 0 CHECK (token_input_count >= 0),
  token_output_count integer NOT NULL DEFAULT 0 CHECK (token_output_count >= 0),
  internal_cost_cents integer NOT NULL DEFAULT 0 CHECK (internal_cost_cents >= 0),
  technical_logs text,
  executed_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX agent_runs_brand_content_idx ON public.agent_runs (brand_profile_id, content_item_id, created_at DESC);
CREATE INDEX agent_runs_content_agent_idx ON public.agent_runs (content_item_id, agent_code);
CREATE INDEX agent_runs_executed_by_idx ON public.agent_runs (executed_by) WHERE executed_by IS NOT NULL;
