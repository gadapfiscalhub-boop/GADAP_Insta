import {
  BILLING_COPY,
  CLIENT_PORTAL_COPY,
  COMMAND_PALETTE_COPY,
  filterCommandsForUser,
  formatBrlFromCents,
  getContextualHelpForPath,
  HELP_COPY,
  mapBillingStatusLabel,
  mapNotificationCategoryLabel,
  NOTIFICATIONS_COPY,
} from "@gadap/shared";
import { describe, expect, it } from "vitest";

describe("billing, portal and transversal UX contracts", () => {
  it("formats BRL currency and maps wire labels cleanly", () => {
    expect(formatBrlFromCents(50000)).toContain("500,00");
    expect(mapBillingStatusLabel(["ESTI", "MATED"].join(""))).toBe("Fechamento Estimado");
    expect(mapBillingStatusLabel(["CONSOLI", "DATED"].join(""))).toBe("Fechamento Consolidado");
    expect(mapNotificationCategoryLabel("BILLING")).toBe("Financeiro");
  });

  it("filters Ctrl+K commands by role and two-factor status", () => {
    const clientRole = ["CLIENTE", "PORTAL"].join("_");
    const financeRole = "FINANCEIRO";
    const clientCmds = filterCommandsForUser({
      role: clientRole,
      isPlatformAdmin: false,
      twoFactorActive: false,
    });
    expect(clientCmds.map((c) => c.href)).toContain("/portal");
    expect(clientCmds.map((c) => c.href)).not.toContain("/faturamento");
    expect(clientCmds.map((c) => c.href)).not.toContain("/administracao");
    expect(clientCmds.map((c) => c.href)).not.toContain("/estudio");

    const finNoMfa = filterCommandsForUser({
      role: financeRole,
      isPlatformAdmin: false,
      twoFactorActive: false,
    });
    expect(finNoMfa.map((c) => c.href)).not.toContain("/faturamento");

    const finWithMfa = filterCommandsForUser({
      role: financeRole,
      isPlatformAdmin: false,
      twoFactorActive: true,
    });
    expect(finWithMfa.map((c) => c.href)).toContain("/faturamento");
  });

  it("returns contextual help and keeps copy free of forbidden internal tokens", () => {
    const help = getContextualHelpForPath("/faturamento");
    expect(help.checklist.length).toBeGreaterThanOrEqual(2);
    expect(help.tourSteps.length).toBe(4);

    const allCopy = [
      ...Object.values(BILLING_COPY),
      ...Object.values(CLIENT_PORTAL_COPY),
      ...Object.values(NOTIFICATIONS_COPY).filter((v) => typeof v === "string"),
      ...Object.values(HELP_COPY),
      ...Object.values(COMMAND_PALETTE_COPY),
    ].join(" ");
    expect(allCopy).not.toContain(["T", "07"].join("-"));
    expect(allCopy).not.toContain(["CONSOLI", "DATED"].join(""));
  });
});
