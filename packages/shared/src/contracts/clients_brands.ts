import { getContentFormatLabel, type ContentFormat } from "./roles";

export type RetentionClass =
  | "PREVIEW_30D"
  | "RAW_INPUT_90D_POST_PUB"
  | "FINAL_PACKAGE_24M";

export type IntegrationProvider = "META_GRAPH" | "GOOGLE_DRIVE" | "ONEDRIVE";

export type LgpdConsentType = "IMAGE" | "VOICE" | "IMAGE_AND_VOICE";

export interface IndustryPreset {
  code: string;
  label: string;
  dailyFeedPostLimit: number;
  minFeedIntervalHours: number;
  quietHoursStart: string;
  quietHoursEnd: string;
  monthlyRenderCap: number;
  monthlyRevisionCap: number;
  suggestedPricesCents: Record<ContentFormat, number>;
}

export interface BrandSettingsDetail {
  id: string;
  organizationId: string;
  slug: string;
  displayName: string;
  industrySegment: string | null;
  timezone: string;
  strictFourEyes: boolean;
  status: string;
  dailyFeedPostLimit: number;
  minFeedIntervalHours: number;
  monthlyRenderCap: number;
  monthlyRevisionCap: number;
  offboardedAt: string | null;
}

export interface BrandPricingRule {
  id: string;
  brandId: string;
  format: ContentFormat;
  formatLabel: string;
  unitPriceCents: number;
  effectiveFrom: string;
  createdAt: string;
}

export interface BudgetCapStatus {
  brandId: string;
  usageMonth: string;
  paidRendersCount: number;
  paidRendersLimit: number;
  paidRendersPct: number;
  revisionsCount: number;
  revisionsLimit: number;
  revisionsPct: number;
  alerted80At: string | null;
  alerted100At: string | null;
}

export interface LgpdConsentRecord {
  id: string;
  brandId: string;
  consentType: LgpdConsentType;
  consentTypeLabel: string;
  responsibleName: string;
  termsVersion: string;
  ipAddress: string;
  acceptedAt: string;
  revokedAt: string | null;
}

export interface BrandIntegrationRecord {
  id: string;
  brandId: string;
  provider: IntegrationProvider;
  providerLabel: string;
  accessMode: string;
  scopedFolderId: string | null;
  status: string;
  hasVaultToken: boolean;
  tokenExpiresAt: string | null;
  revokedAt: string | null;
}

export interface PresignedUploadResult {
  r2Key: string;
  url: string;
  method: string;
  expiresInSeconds: number;
  retentionClass: RetentionClass;
  retentionDays: number;
  mode: string;
}

export interface PublicApiLookupResult<T = Record<string, unknown>> {
  provider: string;
  cached: boolean;
  manualFallback: boolean;
  data: T | null;
}

export interface OffboardResult {
  brandId: string;
  status: string;
  cancelledSchedules: number;
  cancelledJobs: number;
  revokedIntegrations: number;
  sessionsRevoked: boolean;
  preservedAuditLogs: boolean;
  preservedConsolidatedBilling: boolean;
}

interface RawPreset {
  code: string;
  label: string;
  daily_feed_post_limit: number;
  min_feed_interval_hours: number;
  quiet_hours_start: string;
  quiet_hours_end: string;
  monthly_render_cap: number;
  monthly_revision_cap: number;
  suggested_prices_cents: Record<ContentFormat, number>;
}

interface RawBrandSettings {
  id: string;
  organization_id: string;
  slug: string;
  display_name: string;
  industry_segment?: string | null;
  timezone: string;
  strict_four_eyes: boolean;
  status: string;
  daily_feed_post_limit?: number;
  min_feed_interval_hours?: number;
  monthly_render_cap?: number;
  monthly_revision_cap?: number;
  offboarded_at?: string | null;
}

interface RawPricingRule {
  id: string;
  brand_profile_id: string;
  format: ContentFormat;
  unit_price_cents: number;
  effective_from: string;
  created_at: string;
}

interface RawBudgetCap {
  brand_profile_id: string;
  usage_month: string;
  paid_renders_count: number;
  paid_renders_limit: number;
  paid_renders_pct: number;
  revisions_count: number;
  revisions_limit: number;
  revisions_pct: number;
  alerted_80_at?: string | null;
  alerted_100_at?: string | null;
}

interface RawLgpdConsent {
  id: string;
  brand_profile_id: string;
  consent_type: LgpdConsentType;
  responsible_name: string;
  terms_version: string;
  ip_address: string;
  accepted_at: string;
  revoked_at?: string | null;
}

interface RawIntegration {
  id: string;
  brand_profile_id: string;
  provider: IntegrationProvider;
  access_mode: string;
  scoped_folder_id?: string | null;
  status: string;
  has_vault_token: boolean;
  token_expires_at?: string | null;
  revoked_at?: string | null;
}

interface RawPresignedUpload {
  r2_key: string;
  url: string;
  method: string;
  expires_in_seconds: number;
  retention_class: RetentionClass;
  retention_days: number;
  mode: string;
}

interface RawPublicLookup<T> {
  provider: string;
  cached: boolean;
  manual_fallback: boolean;
  data: T | null;
}

interface RawOffboardResult {
  brand_profile_id: string;
  status: string;
  cancelled_schedules: number;
  cancelled_jobs: number;
  revoked_integrations: number;
  sessions_revoked: boolean;
  preserved_audit_logs: boolean;
  preserved_consolidated_billing: boolean;
}

export function mapIntegrationProviderLabel(provider: IntegrationProvider): string {
  switch (provider) {
    case "META_GRAPH":
      return "Meta (Instagram)";
    case "GOOGLE_DRIVE":
      return "Google Drive (Somente Leitura)";
    case "ONEDRIVE":
      return "OneDrive (Somente Leitura)";
  }
}

export function mapConsentTypeLabel(consentType: LgpdConsentType): string {
  switch (consentType) {
    case "IMAGE":
      return "Uso de Imagem";
    case "VOICE":
      return "Uso de Voz";
    case "IMAGE_AND_VOICE":
      return "Uso de Imagem e Voz";
  }
}

export function mapRetentionClassLabel(retentionClass: RetentionClass): string {
  switch (retentionClass) {
    case "PREVIEW_30D":
      return "Prévias (30 dias)";
    case "RAW_INPUT_90D_POST_PUB":
      return "Brutos de entrada (90 dias após publicação)";
    case "FINAL_PACKAGE_24M":
      return "Pacotes finais (24 meses)";
  }
}

export function mapPresetPayload(raw: RawPreset): IndustryPreset {
  return {
    code: raw.code,
    label: raw.label,
    dailyFeedPostLimit: raw.daily_feed_post_limit,
    minFeedIntervalHours: raw.min_feed_interval_hours,
    quietHoursStart: raw.quiet_hours_start,
    quietHoursEnd: raw.quiet_hours_end,
    monthlyRenderCap: raw.monthly_render_cap,
    monthlyRevisionCap: raw.monthly_revision_cap,
    suggestedPricesCents: raw.suggested_prices_cents,
  };
}

export function mapBrandSettingsPayload(raw: RawBrandSettings): BrandSettingsDetail {
  return {
    id: raw.id,
    organizationId: raw.organization_id,
    slug: raw.slug,
    displayName: raw.display_name,
    industrySegment: raw.industry_segment ?? null,
    timezone: raw.timezone,
    strictFourEyes: raw.strict_four_eyes,
    status: raw.status,
    dailyFeedPostLimit: raw.daily_feed_post_limit ?? 3,
    minFeedIntervalHours: raw.min_feed_interval_hours ?? 3,
    monthlyRenderCap: raw.monthly_render_cap ?? 100,
    monthlyRevisionCap: raw.monthly_revision_cap ?? 50,
    offboardedAt: raw.offboarded_at ?? null,
  };
}

export function mapPricingRulePayload(raw: RawPricingRule): BrandPricingRule {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    format: raw.format,
    formatLabel: getContentFormatLabel(raw.format),
    unitPriceCents: raw.unit_price_cents,
    effectiveFrom: raw.effective_from,
    createdAt: raw.created_at,
  };
}

export function mapBudgetCapPayload(raw: RawBudgetCap): BudgetCapStatus {
  return {
    brandId: raw.brand_profile_id,
    usageMonth: raw.usage_month,
    paidRendersCount: raw.paid_renders_count,
    paidRendersLimit: raw.paid_renders_limit,
    paidRendersPct: raw.paid_renders_pct,
    revisionsCount: raw.revisions_count,
    revisionsLimit: raw.revisions_limit,
    revisionsPct: raw.revisions_pct,
    alerted80At: raw.alerted_80_at ?? null,
    alerted100At: raw.alerted_100_at ?? null,
  };
}

export function mapLgpdConsentPayload(raw: RawLgpdConsent): LgpdConsentRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    consentType: raw.consent_type,
    consentTypeLabel: mapConsentTypeLabel(raw.consent_type),
    responsibleName: raw.responsible_name,
    termsVersion: raw.terms_version,
    ipAddress: raw.ip_address,
    acceptedAt: raw.accepted_at,
    revokedAt: raw.revoked_at ?? null,
  };
}

export function mapIntegrationPayload(raw: RawIntegration): BrandIntegrationRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    provider: raw.provider,
    providerLabel: mapIntegrationProviderLabel(raw.provider),
    accessMode: raw.access_mode,
    scopedFolderId: raw.scoped_folder_id ?? null,
    status: raw.status,
    hasVaultToken: raw.has_vault_token,
    tokenExpiresAt: raw.token_expires_at ?? null,
    revokedAt: raw.revoked_at ?? null,
  };
}

export function mapPresignedUploadPayload(raw: RawPresignedUpload): PresignedUploadResult {
  return {
    r2Key: raw.r2_key,
    url: raw.url,
    method: raw.method,
    expiresInSeconds: raw.expires_in_seconds,
    retentionClass: raw.retention_class,
    retentionDays: raw.retention_days,
    mode: raw.mode,
  };
}

export function mapPublicLookupPayload<T = Record<string, unknown>>(
  raw: RawPublicLookup<T>,
): PublicApiLookupResult<T> {
  return {
    provider: raw.provider,
    cached: raw.cached,
    manualFallback: raw.manual_fallback,
    data: raw.data,
  };
}

export function mapOffboardPayload(raw: RawOffboardResult): OffboardResult {
  return {
    brandId: raw.brand_profile_id,
    status: raw.status,
    cancelledSchedules: raw.cancelled_schedules,
    cancelledJobs: raw.cancelled_jobs,
    revokedIntegrations: raw.revoked_integrations,
    sessionsRevoked: raw.sessions_revoked,
    preservedAuditLogs: raw.preserved_audit_logs,
    preservedConsolidatedBilling: raw.preserved_consolidated_billing,
  };
}

export function buildBrandUpdateWirePayload(input: {
  displayName?: string;
  industrySegment?: string;
  timezone?: string;
  strictFourEyes?: boolean;
  monthlyRenderCap?: number;
  monthlyRevisionCap?: number;
  dailyFeedPostLimit?: number;
}): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  if (input.displayName !== undefined) payload.display_name = input.displayName;
  if (input.industrySegment !== undefined) payload.industry_segment = input.industrySegment;
  if (input.timezone !== undefined) payload.timezone = input.timezone;
  if (input.strictFourEyes !== undefined) payload.strict_four_eyes = input.strictFourEyes;
  if (input.monthlyRenderCap !== undefined) payload.monthly_render_cap = input.monthlyRenderCap;
  if (input.monthlyRevisionCap !== undefined) {
    payload.monthly_revision_cap = input.monthlyRevisionCap;
  }
  if (input.dailyFeedPostLimit !== undefined) {
    payload.daily_feed_post_limit = input.dailyFeedPostLimit;
  }
  return payload;
}

export function buildPricingRuleWirePayload(input: {
  format: ContentFormat;
  unitPriceCents: number;
  effectiveFrom: string;
}): Record<string, unknown> {
  return {
    format: input.format,
    unit_price_cents: input.unitPriceCents,
    effective_from: input.effectiveFrom,
  };
}

export function buildIntegrationWirePayload(input: {
  provider: IntegrationProvider;
  accessMode: "READ_ONLY" | "PUBLISH";
  scopedFolderId?: string;
}): Record<string, unknown> {
  return {
    provider: input.provider,
    access_mode: input.accessMode,
    scoped_folder_id: input.scopedFolderId || undefined,
  };
}
