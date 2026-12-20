import {
  BILLING_STATUS_COPY,
  CONTENT_FORMAT_COPY,
  CONTENT_STATUS_COPY,
  ROLE_COPY,
} from "../ux_copy/glossary";

export type BrandRole =
  | "ADMIN_MASTER"
  | "EDITOR"
  | "APROVADOR_EDITORIAL"
  | "APROVADOR_FINAL"
  | "FINANCEIRO"
  | "CLIENTE_PORTAL";

export type PlatformRole = "SUPER_ADMIN";

export type SensitiveRole = PlatformRole | "ADMIN_MASTER" | "FINANCEIRO";

export type ContentStatus =
  | "DRAFT"
  | "PENDING_EDITORIAL"
  | "PENDING_FINAL"
  | "PUBLISHED"
  | "REJECTED"
  | "PAUSED_ON_EDIT"
  | "FAILED_FALLBACK";

export type ContentFormat = "REEL" | "CAROUSEL" | "IMAGE" | "STORY";

export type BillingStatus = "ESTIMATED" | "CONSOLIDATED";

export type AppEnv = "development" | "staging" | "production";

export type EmailAudience = "INTERNAL" | "CLIENT_PORTAL";

export type EmailTransportDriver =
  | "smtp_tls"
  | "microsoft_graph_oauth2"
  | "api_transactional"
  | "memory";

const SENSITIVE_BRAND_ROLES = new Set<BrandRole>(["ADMIN_MASTER", "FINANCEIRO"]);

export function isSensitiveRole(
  role: BrandRole | null | undefined,
  isPlatformAdmin = false,
): boolean {
  if (isPlatformAdmin) {
    return true;
  }
  return role != null && SENSITIVE_BRAND_ROLES.has(role);
}

export function isClientPortalRole(role: BrandRole | null | undefined): boolean {
  return role === "CLIENTE_PORTAL";
}

export function getRoleDisplayLabel(
  role: BrandRole | null | undefined,
  isPlatformAdmin = false,
): string {
  if (isPlatformAdmin) {
    return ROLE_COPY.platformAdmin;
  }
  switch (role) {
    case "ADMIN_MASTER":
      return ROLE_COPY.operationDirector;
    case "EDITOR":
      return ROLE_COPY.contentProducer;
    case "APROVADOR_EDITORIAL":
      return ROLE_COPY.editorialReviewer;
    case "APROVADOR_FINAL":
      return ROLE_COPY.finalApprover;
    case "FINANCEIRO":
      return ROLE_COPY.financialManager;
    case "CLIENTE_PORTAL":
      return ROLE_COPY.client;
    default:
      return ROLE_COPY.contentProducer;
  }
}

export function getContentStatusLabel(status: ContentStatus): string {
  switch (status) {
    case "DRAFT":
      return CONTENT_STATUS_COPY.draft;
    case "PENDING_EDITORIAL":
      return CONTENT_STATUS_COPY.pendingEditorial;
    case "PENDING_FINAL":
      return CONTENT_STATUS_COPY.pendingFinal;
    case "PUBLISHED":
      return CONTENT_STATUS_COPY.published;
    case "REJECTED":
      return CONTENT_STATUS_COPY.rejected;
    case "PAUSED_ON_EDIT":
      return CONTENT_STATUS_COPY.pausedOnEdit;
    case "FAILED_FALLBACK":
      return CONTENT_STATUS_COPY.failedFallback;
  }
}

export function getContentFormatLabel(format: ContentFormat): string {
  switch (format) {
    case "REEL":
      return CONTENT_FORMAT_COPY.reel;
    case "CAROUSEL":
      return CONTENT_FORMAT_COPY.carousel;
    case "IMAGE":
      return CONTENT_FORMAT_COPY.image;
    case "STORY":
      return CONTENT_FORMAT_COPY.story;
  }
}

export function getBillingStatusLabel(status: BillingStatus): string {
  return status === "CONSOLIDATED"
    ? BILLING_STATUS_COPY.consolidated
    : BILLING_STATUS_COPY.estimated;
}

export function normalizeAppEnv(raw: string | undefined): AppEnv {
  if (raw === "production" || raw === "staging") {
    return raw;
  }
  return "development";
}
