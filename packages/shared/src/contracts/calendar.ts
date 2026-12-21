import { CONTENT_STATUS_COPY } from "../ux_copy/glossary";

export type ScheduleStatusWire =
  | "SCHEDULED"
  | "PUBLISHING"
  | "PUBLISHED"
  | "PAUSED_ON_EDIT"
  | "FAILED_FALLBACK"
  | "CANCELLED";

export type HealthSeverityWire = "MEDIUM" | "HIGH" | "CRITICAL";

export interface ScheduleRecord {
  id: string;
  content_item_id: string;
  content_title: string;
  content_format: string;
  status: ScheduleStatusWire;
  scheduled_at_utc: string;
  local_iso: string;
  local_date: string;
  utc_date: string;
  brand_timezone: string;
  day_rollover: boolean;
  is_quiet_hours: boolean;
  fallback_zip_asset_id?: string | null;
  warnings?: string[];
}

export interface HealthAlertRecord {
  code: string;
  severity: HealthSeverityWire;
  title: string;
  message: string;
}

export const SCHEDULE_STATUS_WIRE_TO_LABEL: Record<ScheduleStatusWire, string> = {
  SCHEDULED: "Agendado",
  PUBLISHING: "Em Publicação",
  PUBLISHED: CONTENT_STATUS_COPY.published,
  PAUSED_ON_EDIT: CONTENT_STATUS_COPY.pausedOnEdit,
  FAILED_FALLBACK: CONTENT_STATUS_COPY.failedFallback,
  CANCELLED: "Cancelado",
};

export const HEALTH_SEVERITY_WIRE_TO_LABEL: Record<HealthSeverityWire, string> = {
  MEDIUM: "Atenção",
  HIGH: "Alta Prioridade",
  CRITICAL: "Crítico",
};

export function mapScheduleStatusLabel(status: string): string {
  return SCHEDULE_STATUS_WIRE_TO_LABEL[status as ScheduleStatusWire] ?? status;
}

export function mapHealthSeverityLabel(severity: string): string {
  return HEALTH_SEVERITY_WIRE_TO_LABEL[severity as HealthSeverityWire] ?? severity;
}

export function isQuietHoursLocal(localHour: number): boolean {
  return localHour >= 22 || localHour < 7;
}
