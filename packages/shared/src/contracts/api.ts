import {
  type AppEnv,
  type BrandRole,
  type EmailAudience,
  type EmailTransportDriver,
  getRoleDisplayLabel,
} from "./roles";
import { hasVerifiedTwoFactor } from "./auth";

export interface BrandSummary {
  id: string;
  organizationId: string;
  slug: string;
  displayName: string;
  industrySegment: string | null;
  timezone: string;
  strictFourEyes: boolean;
  status: string;
  role: BrandRole | null;
  roleLabel: string;
}

export interface SessionSnapshot {
  userId: string;
  email: string;
  fullName: string;
  isPlatformAdmin: boolean;
  twoFactorActive: boolean;
  requiresTwoFactorOnboarding: boolean;
  brands: BrandSummary[];
}

export interface OrganizationSummary {
  id: string;
  legalName: string;
  tradeName: string | null;
  cnpj: string | null;
  industrySegment: string | null;
  stateUf: string | null;
  cityName: string | null;
  isActive: boolean;
  createdAt: string;
}

export interface SuperAdminSummary {
  id: string;
  fullName: string;
  email: string;
  status: string;
  twoFactorEnrolledAt: string | null;
}

export interface InviteSummary {
  id: string;
  email: string;
  purpose: string;
  brandId: string | null;
  targetRole: BrandRole | null;
  targetRoleLabel: string;
  targetPlatformAdmin: boolean;
  expiresAt: string;
  usedAt: string | null;
  revokedAt: string | null;
  createdAt: string;
}

export interface EmailHubConfig {
  driver: EmailTransportDriver;
  appEnv: AppEnv;
  fromAddress: string;
  fromName: string;
  stagingRedirectActive: boolean;
  stagingRedirectTarget: string | null;
  credentialsConfigured: boolean;
}

export interface EmailDomainRecord {
  id: string;
  domainName: string;
  transportDriver: EmailTransportDriver;
  spfVerified: boolean;
  dkimVerified: boolean;
  dmarcVerified: boolean;
  isActive: boolean;
  createdAt: string;
}

export interface EmailTemplateRecord {
  id: string;
  templateKey: string;
  audience: EmailAudience;
  audienceLabel: string;
  subjectTemplate: string;
  isActive: boolean;
}

export interface EmailSuppressionRecord {
  id: string;
  email: string;
  reason: string;
  createdAt: string;
}

export interface EmailQueueRecord {
  id: string;
  brandId: string | null;
  templateKey: string;
  audience: EmailAudience;
  intendedRecipient: string;
  actualRecipient: string;
  redirectedToStaging: boolean;
  status: string;
  createdAt: string;
  sentAt: string | null;
}

export interface AuditLogRecord {
  id: number;
  createdAt: string;
  actorUserId: string | null;
  actorRole: string | null;
  brandId: string | null;
  action: string;
  resourceType: string;
  resourceId: string | null;
  httpStatus: number | null;
}

interface RawBrandMembership {
  brand_profile_id: string;
  organization_id: string;
  slug: string;
  display_name: string;
  industry_segment?: string | null;
  timezone: string;
  strict_four_eyes: boolean;
  status: string;
  role?: BrandRole | null;
}

interface RawSessionPayload {
  user_id: string;
  email: string;
  full_name: string;
  is_super_admin: boolean;
  aal: string;
  requires_mfa_onboarding: boolean;
  brands?: RawBrandMembership[];
}

interface RawOrganizationPayload {
  id: string;
  legal_name: string;
  trade_name?: string | null;
  cnpj?: string | null;
  industry_segment?: string | null;
  state_uf?: string | null;
  city_name?: string | null;
  is_active: boolean;
  created_at: string;
}

interface RawSuperAdminPayload {
  id: string;
  full_name: string;
  email: string;
  status: string;
  mfa_enrolled_at?: string | null;
}

interface RawInvitePayload {
  id: string;
  email: string;
  purpose: string;
  brand_profile_id?: string | null;
  target_role?: BrandRole | null;
  target_super_admin: boolean;
  expires_at: string;
  used_at?: string | null;
  revoked_at?: string | null;
  created_at: string;
}

interface RawEmailConfigPayload {
  driver: EmailTransportDriver;
  app_env: AppEnv;
  from_address: string;
  from_name: string;
  staging_redirect_active: boolean;
  staging_redirect_target?: string | null;
  has_credentials_configured: boolean;
}

interface RawEmailDomainPayload {
  id: string;
  domain_name: string;
  transport_driver: EmailTransportDriver;
  spf_verified: boolean;
  dkim_verified: boolean;
  dmarc_verified: boolean;
  is_active: boolean;
  created_at: string;
}

interface RawEmailTemplatePayload {
  id: string;
  template_key: string;
  audience: EmailAudience;
  subject_template: string;
  is_active: boolean;
}

interface RawEmailSuppressionPayload {
  id: string;
  email: string;
  reason: string;
  created_at: string;
}

interface RawEmailQueuePayload {
  id: string;
  brand_profile_id?: string | null;
  template_key: string;
  audience: EmailAudience;
  intended_recipient: string;
  actual_recipient: string;
  redirected_to_staging: boolean;
  status: string;
  created_at: string;
  sent_at?: string | null;
}

interface RawAuditLogPayload {
  id: number;
  created_at: string;
  actor_user_id?: string | null;
  actor_role?: string | null;
  brand_profile_id?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  http_status?: number | null;
}

export function mapBrandPayload(raw: RawBrandMembership): BrandSummary {
  return {
    id: raw.brand_profile_id,
    organizationId: raw.organization_id,
    slug: raw.slug,
    displayName: raw.display_name,
    industrySegment: raw.industry_segment ?? null,
    timezone: raw.timezone,
    strictFourEyes: raw.strict_four_eyes,
    status: raw.status,
    role: raw.role ?? null,
    roleLabel: getRoleDisplayLabel(raw.role ?? null, false),
  };
}

export function mapSessionPayload(raw: RawSessionPayload): SessionSnapshot {
  return {
    userId: raw.user_id,
    email: raw.email,
    fullName: raw.full_name,
    isPlatformAdmin: raw.is_super_admin,
    twoFactorActive: hasVerifiedTwoFactor(raw.aal),
    requiresTwoFactorOnboarding: raw.requires_mfa_onboarding,
    brands: (raw.brands ?? []).map(mapBrandPayload),
  };
}

export function mapOrganizationPayload(raw: RawOrganizationPayload): OrganizationSummary {
  return {
    id: raw.id,
    legalName: raw.legal_name,
    tradeName: raw.trade_name ?? null,
    cnpj: raw.cnpj ?? null,
    industrySegment: raw.industry_segment ?? null,
    stateUf: raw.state_uf ?? null,
    cityName: raw.city_name ?? null,
    isActive: raw.is_active,
    createdAt: raw.created_at,
  };
}

export function mapSuperAdminPayload(raw: RawSuperAdminPayload): SuperAdminSummary {
  return {
    id: raw.id,
    fullName: raw.full_name,
    email: raw.email,
    status: raw.status,
    twoFactorEnrolledAt: raw.mfa_enrolled_at ?? null,
  };
}

export function mapInvitePayload(raw: RawInvitePayload): InviteSummary {
  return {
    id: raw.id,
    email: raw.email,
    purpose: raw.purpose,
    brandId: raw.brand_profile_id ?? null,
    targetRole: raw.target_role ?? null,
    targetRoleLabel: getRoleDisplayLabel(raw.target_role ?? null, raw.target_super_admin),
    targetPlatformAdmin: raw.target_super_admin,
    expiresAt: raw.expires_at,
    usedAt: raw.used_at ?? null,
    revokedAt: raw.revoked_at ?? null,
    createdAt: raw.created_at,
  };
}

export function mapEmailConfigPayload(raw: RawEmailConfigPayload): EmailHubConfig {
  return {
    driver: raw.driver,
    appEnv: raw.app_env,
    fromAddress: raw.from_address,
    fromName: raw.from_name,
    stagingRedirectActive: raw.staging_redirect_active,
    stagingRedirectTarget: raw.staging_redirect_target ?? null,
    credentialsConfigured: raw.has_credentials_configured,
  };
}

export function mapEmailDomainPayload(raw: RawEmailDomainPayload): EmailDomainRecord {
  return {
    id: raw.id,
    domainName: raw.domain_name,
    transportDriver: raw.transport_driver,
    spfVerified: raw.spf_verified,
    dkimVerified: raw.dkim_verified,
    dmarcVerified: raw.dmarc_verified,
    isActive: raw.is_active,
    createdAt: raw.created_at,
  };
}

export function mapEmailTemplatePayload(raw: RawEmailTemplatePayload): EmailTemplateRecord {
  return {
    id: raw.id,
    templateKey: raw.template_key,
    audience: raw.audience,
    audienceLabel: raw.audience === "CLIENT_PORTAL" ? "Portal do Cliente" : "Equipe Interna",
    subjectTemplate: raw.subject_template,
    isActive: raw.is_active,
  };
}

export function mapEmailSuppressionPayload(
  raw: RawEmailSuppressionPayload,
): EmailSuppressionRecord {
  return {
    id: raw.id,
    email: raw.email,
    reason: raw.reason,
    createdAt: raw.created_at,
  };
}

export function mapEmailQueuePayload(raw: RawEmailQueuePayload): EmailQueueRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id ?? null,
    templateKey: raw.template_key,
    audience: raw.audience,
    intendedRecipient: raw.intended_recipient,
    actualRecipient: raw.actual_recipient,
    redirectedToStaging: raw.redirected_to_staging,
    status: raw.status,
    createdAt: raw.created_at,
    sentAt: raw.sent_at ?? null,
  };
}

export function mapAuditLogPayload(raw: RawAuditLogPayload): AuditLogRecord {
  return {
    id: raw.id,
    createdAt: raw.created_at,
    actorUserId: raw.actor_user_id ?? null,
    actorRole: raw.actor_role ?? null,
    brandId: raw.brand_profile_id ?? null,
    action: raw.action,
    resourceType: raw.resource_type,
    resourceId: raw.resource_id ?? null,
    httpStatus: raw.http_status ?? null,
  };
}

export function mapAuditActionLabel(action: string): string {
  const labels: Record<string, string> = {
    "mfa.enrolled": "Verificação em duas etapas ativada",
    "mfa.aal2_required_denied": "Acesso bloqueado por falta de verificação em duas etapas",
    "brand.switched": "Troca de marca ativa",
    "brand.cross_brand_denied": "Tentativa bloqueada de acesso entre marcas",
    "invite.created": "Convite seguro emitido",
    "invite.accepted": "Convite aceito",
    "invite.revoked": "Convite revogado",
    "organization.created": "Empresa cadastrada",
    "organization.updated": "Empresa atualizada",
    "brand.created": "Marca criada",
    "super_admin.promoted": "Administrador da Plataforma adicionado",
    "super_admin.revoked": "Administrador da Plataforma removido",
    "sessions.kill_switch": "Encerramento imediato de sessões",
    "email.dispatched": "E-mail enviado",
    "email.suppressed": "E-mail suprimido pela lista de bloqueio",
    "email.failed": "Falha no envio de e-mail",
  };
  return labels[action] ?? action;
}

export function mapEmailStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    QUEUED: "Na fila",
    SENT: "Enviado",
    SUPPRESSED: "Suprimido",
    FAILED: "Falhou",
    REDIRECTED_STAGING: "Redirecionado (teste)",
  };
  return labels[status] ?? status;
}

export function mapEmailDriverLabel(driver: EmailTransportDriver): string {
  switch (driver) {
    case "smtp_tls":
      return "SMTP com TLS (Zoho Mail / Genérico)";
    case "microsoft_graph_oauth2":
      return "Microsoft Graph OAuth 2.0 (Outlook / 365)";
    case "api_transactional":
      return "API Transacional (ZeptoMail / Resend / SES)";
    case "memory":
      return "Simulação em Memória (Local)";
  }
}

export function mapBrandStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    ACTIVE: "Ativa",
    PAUSED: "Pausada",
    OFFBOARDED: "Encerrada",
  };
  return labels[status] ?? status;
}
