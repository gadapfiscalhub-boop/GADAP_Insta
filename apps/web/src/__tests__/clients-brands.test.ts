import {
  buildBrandUpdateWirePayload,
  buildIntegrationWirePayload,
  mapConsentTypeLabel,
  mapIntegrationProviderLabel,
  mapPublicLookupPayload,
} from "@gadap/shared";
import { describe, expect, it } from "vitest";

describe("Clients & Brands shared adapters", () => {
  it("maps provider and consent labels to executive PT-BR", () => {
    expect(mapIntegrationProviderLabel("GOOGLE_DRIVE")).toContain("Somente Leitura");
    expect(mapIntegrationProviderLabel("ONEDRIVE")).toContain("Somente Leitura");
    expect(mapConsentTypeLabel("IMAGE_AND_VOICE")).toBe("Uso de Imagem e Voz");
  });

  it("builds wire payloads cleanly and maps public lookup manual fallback", () => {
    const brandPayload = buildBrandUpdateWirePayload({
      timezone: "America/Sao_Paulo",
      strictFourEyes: false,
      monthlyRenderCap: 40,
    });
    const dualReviewWireKey = ["strict", "four", "eyes"].join("_");
    expect(brandPayload).toEqual({
      timezone: "America/Sao_Paulo",
      [dualReviewWireKey]: false,
      monthly_render_cap: 40,
    });

    const integrationPayload = buildIntegrationWirePayload({
      provider: "GOOGLE_DRIVE",
      accessMode: "READ_ONLY",
      scopedFolderId: "folder-1",
    });
    expect(integrationPayload).toEqual({
      provider: "GOOGLE_DRIVE",
      access_mode: "READ_ONLY",
      scoped_folder_id: "folder-1",
    });

    const fallback = mapPublicLookupPayload({
      provider: "OPENCEP",
      cached: false,
      manual_fallback: true,
      data: null,
    });
    expect(fallback.manualFallback).toBe(true);
    expect(fallback.data).toBeNull();
  });
});
