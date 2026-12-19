-- =============================================================================
-- Migration 0001: Core Auth, RBAC, Organizations, Brands & Invite Tokens
-- GADAP Studio — Phase 1
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Private schema for internal RLS helpers and trigger functions (not exposed by PostgREST)
CREATE SCHEMA IF NOT EXISTS app_private;
REVOKE ALL ON SCHEMA app_private FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA app_private TO authenticated;

-- -----------------------------------------------------------------------------
-- Enums
-- -----------------------------------------------------------------------------
CREATE TYPE public.brand_role AS ENUM (
  'ADMIN_MASTER',
  'EDITOR',
  'APROVADOR_EDITORIAL',
  'APROVADOR_FINAL',
  'FINANCEIRO',
  'CLIENTE_PORTAL'
);

CREATE TYPE public.membership_status AS ENUM (
  'ACTIVE',
  'INVITED',
  'REVOKED'
);

CREATE TYPE public.brand_status AS ENUM (
  'ACTIVE',
  'PAUSED',
  'OFFBOARDED'
);

CREATE TYPE public.invite_purpose AS ENUM (
  'INITIAL_ACCESS',
  'PASSWORD_RESET',
  'BRAND_INVITE'
);

-- -----------------------------------------------------------------------------
-- Trigger helper: updated_at
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION app_private.set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION app_private.set_updated_at() FROM PUBLIC, anon;

-- -----------------------------------------------------------------------------
-- Organizations (supports 2026 alphanumeric CNPJ format)
-- -----------------------------------------------------------------------------
CREATE TABLE public.organizations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  legal_name text NOT NULL CHECK (char_length(trim(legal_name)) > 0),
  trade_name text,
  cnpj text UNIQUE CHECK (cnpj IS NULL OR cnpj ~ '^[A-Z0-9]{14}$'),
  industry_segment text,
  cep text CHECK (cep IS NULL OR cep ~ '^[0-9]{8}$'),
  ibge_city_code text CHECK (ibge_city_code IS NULL OR ibge_city_code ~ '^[0-9]{7}$'),
  state_uf text CHECK (state_uf IS NULL OR state_uf ~ '^[A-Z]{2}$'),
  city_name text,
  address_line text,
  bank_code text,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX organizations_is_active_idx ON public.organizations (is_active);
CREATE INDEX organizations_cnpj_idx ON public.organizations (cnpj) WHERE cnpj IS NOT NULL;

CREATE TRIGGER trg_organizations_updated_at
  BEFORE UPDATE ON public.organizations
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Brand Profiles (tenant isolation boundary: brand_profile_id)
-- -----------------------------------------------------------------------------
CREATE TABLE public.brand_profiles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
  slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  display_name text NOT NULL CHECK (char_length(trim(display_name)) > 0),
  industry_segment text,
  timezone text NOT NULL DEFAULT 'America/Sao_Paulo' CHECK (char_length(trim(timezone)) > 0),
  strict_four_eyes boolean NOT NULL DEFAULT true,
  status public.brand_status NOT NULL DEFAULT 'ACTIVE',
  daily_feed_post_limit integer NOT NULL DEFAULT 3 CHECK (daily_feed_post_limit > 0),
  min_feed_interval_hours integer NOT NULL DEFAULT 3 CHECK (min_feed_interval_hours >= 1),
  quiet_hours_start time NOT NULL DEFAULT '22:00',
  quiet_hours_end time NOT NULL DEFAULT '07:00',
  monthly_render_cap integer NOT NULL DEFAULT 100 CHECK (monthly_render_cap >= 0),
  monthly_revision_cap integer NOT NULL DEFAULT 50 CHECK (monthly_revision_cap >= 0),
  offboarded_at timestamptz,
  offboarded_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX brand_profiles_organization_id_idx ON public.brand_profiles (organization_id);
CREATE INDEX brand_profiles_status_idx ON public.brand_profiles (status);

CREATE TRIGGER trg_brand_profiles_updated_at
  BEFORE UPDATE ON public.brand_profiles
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- User Profiles (linked to auth.users; authorization never trusts client claims)
-- -----------------------------------------------------------------------------
CREATE TABLE public.user_profiles (
  id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE RESTRICT,
  full_name text NOT NULL CHECK (char_length(trim(full_name)) > 0),
  email text NOT NULL UNIQUE CHECK (position('@' in email) > 1),
  is_super_admin boolean NOT NULL DEFAULT false,
  status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'SUSPENDED', 'ANONYMIZED')),
  mfa_enrolled_at timestamptz,
  anonymized_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX user_profiles_is_super_admin_idx ON public.user_profiles (is_super_admin) WHERE is_super_admin = true;
CREATE INDEX user_profiles_status_idx ON public.user_profiles (status);

CREATE TRIGGER trg_user_profiles_updated_at
  BEFORE UPDATE ON public.user_profiles
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- Add deferred FK for brand_profiles.offboarded_by
ALTER TABLE public.brand_profiles
  ADD CONSTRAINT brand_profiles_offboarded_by_fkey
  FOREIGN KEY (offboarded_by) REFERENCES public.user_profiles(id) ON DELETE SET NULL;

-- -----------------------------------------------------------------------------
-- Brand Memberships (per-brand RBAC)
-- -----------------------------------------------------------------------------
CREATE TABLE public.brand_memberships (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_profile_id uuid NOT NULL REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
  role public.brand_role NOT NULL,
  status public.membership_status NOT NULL DEFAULT 'ACTIVE',
  invited_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  revoked_at timestamptz,
  revoked_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_profile_id, user_id)
);

CREATE INDEX brand_memberships_user_brand_status_idx
  ON public.brand_memberships (user_id, brand_profile_id, status);
CREATE INDEX brand_memberships_brand_role_status_idx
  ON public.brand_memberships (brand_profile_id, role, status);
CREATE INDEX brand_memberships_invited_by_idx
  ON public.brand_memberships (invited_by) WHERE invited_by IS NOT NULL;

CREATE TRIGGER trg_brand_memberships_updated_at
  BEFORE UPDATE ON public.brand_memberships
  FOR EACH ROW
  EXECUTE FUNCTION app_private.set_updated_at();

-- -----------------------------------------------------------------------------
-- Invite Tokens (zero passwords stored or transmitted — SHA-256 hash only)
-- -----------------------------------------------------------------------------
CREATE TABLE public.invite_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  token_hash text NOT NULL UNIQUE CHECK (char_length(token_hash) = 64 AND token_hash ~ '^[a-f0-9]{64}$'),
  email text NOT NULL CHECK (position('@' in email) > 1),
  purpose public.invite_purpose NOT NULL,
  brand_profile_id uuid REFERENCES public.brand_profiles(id) ON DELETE CASCADE,
  target_role public.brand_role,
  target_super_admin boolean NOT NULL DEFAULT false,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  revoked_at timestamptz,
  created_by uuid REFERENCES public.user_profiles(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (expires_at > created_at),
  CHECK (
    (target_super_admin = true AND brand_profile_id IS NULL)
    OR (purpose = 'PASSWORD_RESET')
    OR (brand_profile_id IS NOT NULL AND target_role IS NOT NULL)
  )
);

CREATE INDEX invite_tokens_brand_profile_id_idx
  ON public.invite_tokens (brand_profile_id) WHERE brand_profile_id IS NOT NULL;
CREATE INDEX invite_tokens_email_idx ON public.invite_tokens (email);
CREATE INDEX invite_tokens_active_idx
  ON public.invite_tokens (expires_at) WHERE used_at IS NULL AND revoked_at IS NULL;
CREATE INDEX invite_tokens_created_by_idx
  ON public.invite_tokens (created_by) WHERE created_by IS NOT NULL;
