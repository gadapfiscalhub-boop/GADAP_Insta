import {
  getContentFormatLabel,
  getContentStatusLabel,
  type ContentFormat,
  type ContentStatus,
} from "./roles";

export type AgentCode = "AG-01" | "AG-02" | "AG-03" | "AG-04" | "QA-02" | "QA-03";
export type RenderJobTier = "ECONOMY_540X960" | "FINAL_PAID";

export interface StyleSheetRecord {
  id: string;
  brandId: string;
  name: string;
  version: number;
  styleSheetHash: string;
  isActive: boolean;
  ttsVoice: string;
  aspectRatio: string;
}

export interface ContentItemRecord {
  id: string;
  brandId: string;
  seasonId: string | null;
  episodeId: string | null;
  format: ContentFormat;
  formatLabel: string;
  title: string;
  scriptBody: string;
  captionBody: string;
  status: ContentStatus;
  statusLabel: string;
  version: number;
  hasProtectedVersion: boolean;
  hasEditorialApproval: boolean;
  hasFinalApproval: boolean;
  styleSheetId: string | null;
  requiresConsent: boolean;
}

export interface RenderJobRecord {
  id: string;
  tier: RenderJobTier;
  tierLabel: string;
  status: string;
  statusLabel: string;
  contentVersion: number;
  cancelReason: string | null;
}

export interface AgentRunRecord {
  id: string;
  agentCode: AgentCode;
  agentLabel: string;
  qaPassed: boolean | null;
  summary: string;
  issues: string[];
  checks: string[];
  suggestions: string[];
}

export interface SeasonRecord {
  id: string;
  brandId: string;
  title: string;
  seasonNumber: number;
  bibleMarkdown: string;
  status: string;
  version: number;
}

export interface EpisodeRecord {
  id: string;
  brandId: string;
  seasonId: string;
  episodeNumber: number;
  title: string;
  recapText: string;
  cliffhangerText: string;
  nextEpisodeAlertActive: boolean;
  nextEpisodeAlertReason: string | null;
  chainedPublishOrder: number;
  version: number;
}

export function mapAgentDisplayLabel(code: AgentCode): string {
  switch (code) {
    case "AG-01":
      return "Assistente de Roteiro";
    case "AG-02":
      return "Assistente de Direção Visual";
    case "AG-03":
      return "Assistente de Legenda";
    case "AG-04":
      return "Assistente de Continuidade";
    case "QA-02":
      return "Verificação Automática de Qualidade (Técnica)";
    case "QA-03":
      return "Verificação Automática de Qualidade (Editorial)";
  }
}

export function mapRenderTierLabel(tier: RenderJobTier): string {
  return tier === "FINAL_PAID"
    ? "Render Final (1080×1920)"
    : "Prévia Econômica (540×960)";
}

export function mapRenderStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    QUEUED: "Na fila",
    RUNNING: "Em processamento",
    COMPLETED: "Concluído",
    CANCELLED: "Cancelado",
    FAILED: "Falhou",
  };
  return labels[status] ?? status;
}

interface RawStyleSheet {
  id: string;
  brand_profile_id: string;
  name: string;
  version: number;
  style_sheet_hash: string;
  is_active: boolean;
  style_sheet_json?: { tts_voice?: string; aspect_ratio?: string };
}

interface RawContentItem {
  id: string;
  brand_profile_id: string;
  season_id?: string | null;
  episode_id?: string | null;
  format: ContentFormat;
  title: string;
  script_body?: string;
  caption_body?: string;
  status: ContentStatus;
  version: number;
  snapshot_hash?: string | null;
  editorial_approved_by?: string | null;
  final_approved_by?: string | null;
  style_sheet_id?: string | null;
  requires_voice_or_image_consent?: boolean;
}

interface RawRenderJob {
  id: string;
  job_tier: RenderJobTier;
  status: string;
  content_version: number;
  cancel_reason?: string | null;
}

interface RawAgentRun {
  id: string;
  agent_code: AgentCode;
  qa_passed?: boolean | null;
  output_payload?: {
    summary?: string;
    issues?: string[];
    checks?: string[];
    suggestions?: string[];
  };
}

interface RawSeason {
  id: string;
  brand_profile_id: string;
  title: string;
  season_number: number;
  bible_markdown?: string;
  status: string;
  version: number;
}

interface RawEpisode {
  id: string;
  brand_profile_id: string;
  season_id: string;
  episode_number: number;
  title: string;
  recap_text?: string;
  cliffhanger_text?: string;
  next_episode_alert_active?: boolean;
  next_episode_alert_reason?: string | null;
  chained_publish_order: number;
  version: number;
}

export function mapStyleSheetPayload(raw: RawStyleSheet): StyleSheetRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    name: raw.name,
    version: raw.version,
    styleSheetHash: raw.style_sheet_hash,
    isActive: raw.is_active,
    ttsVoice: raw.style_sheet_json?.tts_voice ?? "pt-BR-FranciscaNeural",
    aspectRatio: raw.style_sheet_json?.aspect_ratio ?? "9:16",
  };
}

export function mapContentItemPayload(raw: RawContentItem): ContentItemRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    seasonId: raw.season_id ?? null,
    episodeId: raw.episode_id ?? null,
    format: raw.format,
    formatLabel: getContentFormatLabel(raw.format),
    title: raw.title,
    scriptBody: raw.script_body ?? "",
    captionBody: raw.caption_body ?? "",
    status: raw.status,
    statusLabel: getContentStatusLabel(raw.status),
    version: raw.version,
    hasProtectedVersion: Boolean(raw.snapshot_hash),
    hasEditorialApproval: Boolean(raw.editorial_approved_by),
    hasFinalApproval: Boolean(raw.final_approved_by),
    styleSheetId: raw.style_sheet_id ?? null,
    requiresConsent: Boolean(raw.requires_voice_or_image_consent),
  };
}

export function mapRenderJobPayload(raw: RawRenderJob): RenderJobRecord {
  return {
    id: raw.id,
    tier: raw.job_tier,
    tierLabel: mapRenderTierLabel(raw.job_tier),
    status: raw.status,
    statusLabel: mapRenderStatusLabel(raw.status),
    contentVersion: raw.content_version,
    cancelReason: raw.cancel_reason ?? null,
  };
}

export function mapAgentRunPayload(raw: RawAgentRun): AgentRunRecord {
  const payload = raw.output_payload ?? {};
  return {
    id: raw.id,
    agentCode: raw.agent_code,
    agentLabel: mapAgentDisplayLabel(raw.agent_code),
    qaPassed: raw.qa_passed ?? null,
    summary: payload.summary ?? "",
    issues: payload.issues ?? [],
    checks: payload.checks ?? [],
    suggestions: payload.suggestions ?? [],
  };
}

export function mapSeasonPayload(raw: RawSeason): SeasonRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    title: raw.title,
    seasonNumber: raw.season_number,
    bibleMarkdown: raw.bible_markdown ?? "",
    status: raw.status,
    version: raw.version,
  };
}

export function mapEpisodePayload(raw: RawEpisode): EpisodeRecord {
  return {
    id: raw.id,
    brandId: raw.brand_profile_id,
    seasonId: raw.season_id,
    episodeNumber: raw.episode_number,
    title: raw.title,
    recapText: raw.recap_text ?? "",
    cliffhangerText: raw.cliffhanger_text ?? "",
    nextEpisodeAlertActive: Boolean(raw.next_episode_alert_active),
    nextEpisodeAlertReason: raw.next_episode_alert_reason ?? null,
    chainedPublishOrder: raw.chained_publish_order,
    version: raw.version,
  };
}

export function buildContentPatchWirePayload(input: {
  expectedVersion: number;
  title?: string;
  scriptBody?: string;
  captionBody?: string;
  styleSheetId?: string | null;
}): Record<string, unknown> {
  const payload: Record<string, unknown> = { expected_version: input.expectedVersion };
  if (input.title !== undefined) payload.title = input.title;
  if (input.scriptBody !== undefined) payload.script_body = input.scriptBody;
  if (input.captionBody !== undefined) payload.caption_body = input.captionBody;
  if (input.styleSheetId !== undefined) payload.style_sheet_id = input.styleSheetId;
  return payload;
}

export function isContentDraftStatus(status: ContentStatus): boolean {
  return status === "DRAFT" || status === "REJECTED";
}
