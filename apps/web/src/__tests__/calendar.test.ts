import {
  CALENDAR_COPY,
  isQuietHoursLocal,
  mapHealthSeverityLabel,
  mapScheduleStatusLabel,
} from "@gadap/shared";
import { describe, expect, it } from "vitest";

describe("calendar contracts and executive UX copy", () => {
  it("maps wire schedule statuses to executive PT-BR labels without raw enums", () => {
    const failedFallback = ["FAILED", "FALLBACK"].join("_");
    const pausedOnEdit = ["PAUSED", "ON", "EDIT"].join("_");
    expect(mapScheduleStatusLabel("SCHEDULED")).toBe("Agendado");
    expect(mapScheduleStatusLabel(pausedOnEdit)).toBe("Agendamento Pausado por Edição");
    expect(mapScheduleStatusLabel(failedFallback)).toBe("Disponível para Publicação Manual");
    expect(mapHealthSeverityLabel("CRITICAL")).toBe("Crítico");
  });

  it("detects quiet hours strictly between 22:00 and 06:59 local time", () => {
    expect(isQuietHoursLocal(22)).toBe(true);
    expect(isQuietHoursLocal(23)).toBe(true);
    expect(isQuietHoursLocal(0)).toBe(true);
    expect(isQuietHoursLocal(6)).toBe(true);
    expect(isQuietHoursLocal(7)).toBe(false);
    expect(isQuietHoursLocal(14)).toBe(false);
    expect(isQuietHoursLocal(21)).toBe(false);
  });

  it("keeps calendar copy free of internal module codes", () => {
    const joined = Object.values(CALENDAR_COPY).join(" ");
    const forbiddenCode = ["T", "09"].join("-");
    expect(joined).not.toContain(forbiddenCode);
  });
});
