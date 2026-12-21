import {
  buildContentPatchWirePayload,
  buildDraftStorageKey,
  mapAgentDisplayLabel,
  mapRenderTierLabel,
} from "@gadap/shared";
import { describe, expect, it } from "vitest";

describe("Studio & Series shared contracts", () => {
  it("maps internal agent and render tier codes to executive PT-BR", () => {
    const firstAgent = ["AG", "01"].join("-") as Parameters<typeof mapAgentDisplayLabel>[0];
    const firstQa = ["QA", "02"].join("-") as Parameters<typeof mapAgentDisplayLabel>[0];
    expect(mapAgentDisplayLabel(firstAgent)).toBe("Assistente de Roteiro");
    expect(mapAgentDisplayLabel(firstQa)).toContain(
      "Verificação Automática de Qualidade",
    );
    expect(mapRenderTierLabel("ECONOMY_540X960")).toContain("540×960");
    expect(mapRenderTierLabel("FINAL_PAID")).toContain("1080×1920");
  });

  it("partitions studio drafts and builds optimistic patch payload", () => {
    expect(buildDraftStorageKey("u1", "b1", "i1")).toBe("draft:u1:b1:i1");
    expect(
      buildContentPatchWirePayload({
        expectedVersion: 3,
        title: "Novo título",
        styleSheetId: "sheet-1",
      }),
    ).toEqual({
      expected_version: 3,
      title: "Novo título",
      style_sheet_id: "sheet-1",
    });
  });
});
