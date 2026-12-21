-- =============================================================================
-- Migration 0010: Least-Privilege Worker Schema & Atomic Queue RPCs (Risk #15)
-- GADAP Studio — Phase 5
--
-- Notes:
-- - Worker never uses unrestricted `service_role` or accesses `invite_tokens`,
--   `billing_*`, or `user_profiles`.
-- - All queue claims use `FOR UPDATE SKIP LOCKED` to guarantee zero duplicates.
-- - `audit_logs` remains append-only (INSERT only).
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS app_worker;
REVOKE ALL ON SCHEMA app_worker FROM PUBLIC, anon;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gadap_worker') THEN
    CREATE ROLE gadap_worker NOLOGIN;
  END IF;
EXCEPTION
  WHEN insufficient_privilege THEN NULL;
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gadap_worker') THEN
    GRANT USAGE ON SCHEMA app_worker TO gadap_worker;
  END IF;
EXCEPTION
  WHEN insufficient_privilege THEN NULL;
END $$;

-- -----------------------------------------------------------------------------
-- 1. Atomically claim next QUEUED render job (FOR UPDATE SKIP LOCKED)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.claim_next_render_job(p_worker_id text)
RETURNS TABLE (
  job_id uuid,
  brand_profile_id uuid,
  content_item_id uuid,
  job_tier public.render_job_tier,
  snapshot_hash text,
  content_version integer,
  content_format public.content_format,
  title text,
  script_body text,
  caption_body text,
  style_sheet_id uuid,
  style_sheet_hash text,
  style_sheet_json jsonb,
  requires_voice_or_image_consent boolean,
  has_active_lgpd boolean
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_job_id uuid;
BEGIN
  SELECT rj.id
    INTO v_job_id
    FROM public.render_jobs rj
   WHERE rj.status = 'QUEUED'
   ORDER BY rj.created_at ASC
   LIMIT 1
   FOR UPDATE SKIP LOCKED;

  IF v_job_id IS NULL THEN
    RETURN;
  END IF;

  UPDATE public.render_jobs
     SET status = 'RUNNING',
         started_at = now(),
         updated_at = now(),
         technical_logs = concat_ws(
           E'\n',
           nullif(technical_logs, ''),
           format('[%s] claimed_by=%s', to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), coalesce(left(p_worker_id, 80), 'worker'))
         )
   WHERE id = v_job_id;

  RETURN QUERY
    SELECT rj.id AS job_id,
           rj.brand_profile_id,
           rj.content_item_id,
           rj.job_tier,
           rj.snapshot_hash,
           rj.content_version,
           ci.format AS content_format,
           ci.title,
           ci.script_body,
           ci.caption_body,
           ci.style_sheet_id,
           ci.style_sheet_hash,
           ss.style_sheet_json,
           ci.requires_voice_or_image_consent,
           EXISTS (
             SELECT 1
               FROM public.lgpd_consents lc
              WHERE lc.brand_profile_id = rj.brand_profile_id
                AND lc.revoked_at IS NULL
           ) AS has_active_lgpd
      FROM public.render_jobs rj
      JOIN public.content_items ci ON ci.id = rj.content_item_id
      LEFT JOIN public.brand_style_sheets ss ON ss.id = ci.style_sheet_id
     WHERE rj.id = v_job_id;
END;
$$;

REVOKE ALL ON FUNCTION app_worker.claim_next_render_job(text) FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- 2. Zombie & LGPD checkpoint between every pipeline stage
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.check_render_job_valid(p_job_id uuid)
RETURNS TABLE (
  job_status public.render_job_status,
  cancel_reason text,
  current_version integer,
  current_snapshot_hash text,
  is_archived boolean,
  requires_voice_or_image_consent boolean,
  has_active_lgpd boolean,
  is_valid boolean
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  RETURN QUERY
    SELECT rj.status AS job_status,
           rj.cancel_reason,
           ci.version AS current_version,
           ci.snapshot_hash AS current_snapshot_hash,
           ci.is_archived,
           ci.requires_voice_or_image_consent,
           EXISTS (
             SELECT 1
               FROM public.lgpd_consents lc
              WHERE lc.brand_profile_id = rj.brand_profile_id
                AND lc.revoked_at IS NULL
           ) AS has_active_lgpd,
           (
             rj.status = 'RUNNING'
             AND NOT ci.is_archived
             AND ci.version = rj.content_version
             AND (rj.snapshot_hash IS NULL OR ci.snapshot_hash IS NOT DISTINCT FROM rj.snapshot_hash)
             AND (
               NOT ci.requires_voice_or_image_consent
               OR EXISTS (
                 SELECT 1
                   FROM public.lgpd_consents lc
                  WHERE lc.brand_profile_id = rj.brand_profile_id
                    AND lc.revoked_at IS NULL
               )
             )
           ) AS is_valid
      FROM public.render_jobs rj
      JOIN public.content_items ci ON ci.id = rj.content_item_id
     WHERE rj.id = p_job_id;
END;
$$;

REVOKE ALL ON FUNCTION app_worker.check_render_job_valid(uuid) FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- 3. Complete render job atomically (writes media_asset + audit_logs)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.complete_render_job(
  p_job_id uuid,
  p_r2_key text,
  p_retention_class public.retention_class,
  p_expires_at timestamptz,
  p_detected_mime text,
  p_file_size_bytes bigint,
  p_duration_seconds numeric,
  p_codec text,
  p_width integer,
  p_height integer,
  p_sha256 text,
  p_public_manifest jsonb,
  p_technical_logs text
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_brand_id uuid;
  v_content_item_id uuid;
  v_asset_id uuid;
BEGIN
  SELECT rj.brand_profile_id, rj.content_item_id
    INTO v_brand_id, v_content_item_id
    FROM public.render_jobs rj
   WHERE rj.id = p_job_id
   FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'render job not found' USING ERRCODE = '23503';
  END IF;

  INSERT INTO public.media_assets (
    brand_profile_id,
    content_item_id,
    r2_key,
    retention_class,
    expires_at,
    detected_mime,
    file_size_bytes,
    duration_seconds,
    codec,
    width,
    height,
    sha256_checksum,
    public_manifest
  ) VALUES (
    v_brand_id,
    v_content_item_id,
    p_r2_key,
    p_retention_class,
    p_expires_at,
    p_detected_mime,
    p_file_size_bytes,
    p_duration_seconds,
    p_codec,
    p_width,
    p_height,
    p_sha256,
    coalesce(p_public_manifest, '{}'::jsonb)
  )
  RETURNING id INTO v_asset_id;

  -- DB trigger app_private.guard_render_job_lifecycle enforces zombie guard
  UPDATE public.render_jobs
     SET status = 'COMPLETED',
         output_media_asset_id = v_asset_id,
         technical_logs = coalesce(p_technical_logs, technical_logs),
         completed_at = now(),
         updated_at = now()
   WHERE id = p_job_id;

  INSERT INTO public.audit_logs (
    actor_user_id,
    actor_role,
    brand_profile_id,
    action,
    resource_type,
    resource_id,
    metadata
  ) VALUES (
    NULL,
    'WORKER',
    v_brand_id,
    'render_job.completed',
    'render_job',
    p_job_id::text,
    jsonb_build_object(
      'media_asset_id', v_asset_id::text,
      'retention_class', p_retention_class::text,
      'file_size_bytes', p_file_size_bytes
    )
  );

  RETURN v_asset_id;
END;
$$;

REVOKE ALL ON FUNCTION app_worker.complete_render_job(uuid, text, public.retention_class, timestamptz, text, bigint, numeric, text, integer, integer, text, jsonb, text) FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- 4. Fail or cancel render job (append-only audit)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.fail_or_cancel_render_job(
  p_job_id uuid,
  p_status public.render_job_status,
  p_reason text,
  p_technical_logs text
)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_brand_id uuid;
BEGIN
  IF p_status NOT IN ('FAILED', 'CANCELLED') THEN
    RAISE EXCEPTION 'invalid terminal worker status: %', p_status USING ERRCODE = '22023';
  END IF;

  SELECT rj.brand_profile_id
    INTO v_brand_id
    FROM public.render_jobs rj
   WHERE rj.id = p_job_id
   FOR UPDATE;

  IF NOT FOUND THEN
    RETURN false;
  END IF;

  UPDATE public.render_jobs
     SET status = p_status,
         cancel_reason = CASE WHEN p_status = 'CANCELLED' THEN coalesce(left(p_reason, 200), 'WORKER_CANCELLED') ELSE cancel_reason END,
         cancelled_at = CASE WHEN p_status = 'CANCELLED' THEN coalesce(cancelled_at, now()) ELSE cancelled_at END,
         technical_logs = coalesce(p_technical_logs, technical_logs),
         updated_at = now()
   WHERE id = p_job_id;

  INSERT INTO public.audit_logs (
    actor_user_id,
    actor_role,
    brand_profile_id,
    action,
    resource_type,
    resource_id,
    metadata
  ) VALUES (
    NULL,
    'WORKER',
    v_brand_id,
    CASE WHEN p_status = 'CANCELLED' THEN 'render_job.cancelled' ELSE 'render_job.failed' END,
    'render_job',
    p_job_id::text,
    jsonb_build_object('reason', coalesce(left(p_reason, 200), ''))
  );

  RETURN true;
END;
$$;

REVOKE ALL ON FUNCTION app_worker.fail_or_cancel_render_job(uuid, public.render_job_status, text, text) FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- 5. Worker health heartbeat upsert
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.upsert_worker_heartbeat(
  p_service_name text,
  p_consecutive_failures integer,
  p_last_error text,
  p_metadata jsonb
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  INSERT INTO public.health_heartbeats (
    service_name,
    last_heartbeat_at,
    consecutive_failures,
    last_error,
    metadata,
    updated_at
  ) VALUES (
    p_service_name,
    now(),
    greatest(0, coalesce(p_consecutive_failures, 0)),
    left(p_last_error, 300),
    coalesce(p_metadata, '{}'::jsonb),
    now()
  )
  ON CONFLICT (service_name) DO UPDATE
    SET last_heartbeat_at = now(),
        consecutive_failures = greatest(0, coalesce(EXCLUDED.consecutive_failures, 0)),
        last_error = EXCLUDED.last_error,
        metadata = EXCLUDED.metadata,
        updated_at = now();
END;
$$;

REVOKE ALL ON FUNCTION app_worker.upsert_worker_heartbeat(text, integer, text, jsonb) FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- 6. Claim due publication schedules (FOR UPDATE SKIP LOCKED)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.claim_due_publications(
  p_now_utc timestamptz,
  p_limit integer
)
RETURNS TABLE (
  schedule_id uuid,
  brand_profile_id uuid,
  brand_timezone text,
  content_item_id uuid,
  content_format public.content_format,
  title text,
  caption_body text,
  scheduled_at_utc timestamptz,
  idempotency_key text,
  snapshot_hash text,
  first_failed_at timestamptz,
  meta_vault_secret_ref text,
  meta_token_expires_at timestamptz
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
  RETURN QUERY
  WITH picked AS (
    SELECT ps.id
      FROM public.publication_schedules ps
     WHERE ps.status = 'SCHEDULED'
       AND ps.scheduled_at_utc <= p_now_utc
     ORDER BY ps.scheduled_at_utc ASC
     LIMIT greatest(1, least(coalesce(p_limit, 10), 100))
     FOR UPDATE SKIP LOCKED
  ),
  updated AS (
    UPDATE public.publication_schedules ps
       SET status = 'PUBLISHING',
           updated_at = now()
      FROM picked
     WHERE ps.id = picked.id
    RETURNING ps.*
  )
  SELECT u.id AS schedule_id,
         u.brand_profile_id,
         bp.timezone AS brand_timezone,
         u.content_item_id,
         ci.format AS content_format,
         ci.title,
         ci.caption_body,
         u.scheduled_at_utc,
         u.idempotency_key,
         u.snapshot_hash,
         u.first_failed_at,
         bi.vault_secret_ref AS meta_vault_secret_ref,
         bi.token_expires_at AS meta_token_expires_at
    FROM updated u
    JOIN public.brand_profiles bp ON bp.id = u.brand_profile_id
    JOIN public.content_items ci ON ci.id = u.content_item_id
    LEFT JOIN public.brand_integrations bi
      ON bi.brand_profile_id = u.brand_profile_id
     AND bi.provider = 'META_GRAPH'
     AND bi.status = 'ACTIVE';
END;
$$;

REVOKE ALL ON FUNCTION app_worker.claim_due_publications(timestamptz, integer) FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- 7. Finalize publication schedule (PUBLISHED, retry SCHEDULED, FAILED_FALLBACK, CANCELLED)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_worker.finalize_publication(
  p_schedule_id uuid,
  p_status public.schedule_status,
  p_external_id text,
  p_error_code text,
  p_first_failed_at timestamptz,
  p_fallback_zip_asset_id uuid
)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_brand_id uuid;
  v_content_item_id uuid;
BEGIN
  IF p_status NOT IN ('PUBLISHED', 'SCHEDULED', 'FAILED_FALLBACK', 'CANCELLED') THEN
    RAISE EXCEPTION 'invalid schedule finalize status: %', p_status USING ERRCODE = '22023';
  END IF;

  SELECT ps.brand_profile_id, ps.content_item_id
    INTO v_brand_id, v_content_item_id
    FROM public.publication_schedules ps
   WHERE ps.id = p_schedule_id
   FOR UPDATE;

  IF NOT FOUND THEN
    RETURN false;
  END IF;

  UPDATE public.publication_schedules
     SET status = p_status,
         published_external_id = coalesce(p_external_id, published_external_id),
         last_error_code = p_error_code,
         first_failed_at = coalesce(p_first_failed_at, first_failed_at),
         fallback_zip_asset_id = coalesce(p_fallback_zip_asset_id, fallback_zip_asset_id),
         updated_at = now()
   WHERE id = p_schedule_id;

  IF p_status = 'PUBLISHED' THEN
    UPDATE public.content_items
       SET status = 'PUBLISHED',
           published_at = coalesce(published_at, now()),
           updated_at = now()
     WHERE id = v_content_item_id;
  ELSIF p_status = 'FAILED_FALLBACK' THEN
    UPDATE public.content_items
       SET status = 'FAILED_FALLBACK',
           updated_at = now()
     WHERE id = v_content_item_id;
  END IF;

  INSERT INTO public.audit_logs (
    actor_user_id,
    actor_role,
    brand_profile_id,
    action,
    resource_type,
    resource_id,
    metadata
  ) VALUES (
    NULL,
    'WORKER',
    v_brand_id,
    format('publication.%s', lower(p_status::text)),
    'publication_schedule',
    p_schedule_id::text,
    jsonb_build_object(
      'error_code', coalesce(left(p_error_code, 120), ''),
      'has_fallback_zip', p_fallback_zip_asset_id IS NOT NULL
    )
  );

  RETURN true;
END;
$$;

REVOKE ALL ON FUNCTION app_worker.finalize_publication(uuid, public.schedule_status, text, text, timestamptz, uuid) FROM PUBLIC, anon;

-- Grant execute strictly to gadap_worker role if present
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gadap_worker') THEN
    GRANT EXECUTE ON FUNCTION app_worker.claim_next_render_job(text) TO gadap_worker;
    GRANT EXECUTE ON FUNCTION app_worker.check_render_job_valid(uuid) TO gadap_worker;
    GRANT EXECUTE ON FUNCTION app_worker.complete_render_job(uuid, text, public.retention_class, timestamptz, text, bigint, numeric, text, integer, integer, text, jsonb, text) TO gadap_worker;
    GRANT EXECUTE ON FUNCTION app_worker.fail_or_cancel_render_job(uuid, public.render_job_status, text, text) TO gadap_worker;
    GRANT EXECUTE ON FUNCTION app_worker.upsert_worker_heartbeat(text, integer, text, jsonb) TO gadap_worker;
    GRANT EXECUTE ON FUNCTION app_worker.claim_due_publications(timestamptz, integer) TO gadap_worker;
    GRANT EXECUTE ON FUNCTION app_worker.finalize_publication(uuid, public.schedule_status, text, text, timestamptz, uuid) TO gadap_worker;
  END IF;
EXCEPTION
  WHEN insufficient_privilege THEN NULL;
END $$;
