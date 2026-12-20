"use client";

import {
  buildBrandUpdateWirePayload,
  buildIntegrationWirePayload,
  buildPricingRuleWirePayload,
  CLIENTS_BRANDS_COPY,
  mapBrandSettingsPayload,
  mapBudgetCapPayload,
  mapIntegrationPayload,
  mapLgpdConsentPayload,
  mapPresignedUploadPayload,
  mapPresetPayload,
  mapPricingRulePayload,
  mapPublicLookupPayload,
  mapRetentionClassLabel,
  mapSessionPayload,
  type BrandIntegrationRecord,
  type BrandPricingRule,
  type BrandSettingsDetail,
  type BudgetCapStatus,
  type ContentFormat,
  type IndustryPreset,
  type LgpdConsentRecord,
  type LgpdConsentType,
  type PresignedUploadResult,
  type RetentionClass,
  type SessionSnapshot,
} from "@gadap/shared";
import {
  AlertTriangle,
  Building2,
  DollarSign,
  FolderOpen,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch, ApiRequestError } from "@/lib/brand/api-client";
import { useBrandStore } from "@/lib/brand/brand-store";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

type BrandTab = "config" | "pricing" | "lgpd" | "files" | "offboard";

export default function ClientsBrandsPage() {
  const router = useRouter();
  const offboardDialogRef = useRef<HTMLDialogElement>(null);
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const setAvailableBrands = useBrandStore((state) => state.setAvailableBrands);

  const [tab, setTab] = useState<BrandTab>("config");
  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [presets, setPresets] = useState<IndustryPreset[]>([]);
  const [settings, setSettings] = useState<BrandSettingsDetail | null>(null);
  const [budget, setBudget] = useState<BudgetCapStatus | null>(null);
  const [pricingRules, setPricingRules] = useState<BrandPricingRule[]>([]);
  const [consents, setConsents] = useState<LgpdConsentRecord[]>([]);
  const [integrations, setIntegrations] = useState<BrandIntegrationRecord[]>([]);
  const [lastUpload, setLastUpload] = useState<PresignedUploadResult | null>(null);

  // Form states
  const [selectedPreset, setSelectedPreset] = useState("");
  const [timezoneInput, setTimezoneInput] = useState("America/Sao_Paulo");
  const [twoPersonReview, setTwoPersonReview] = useState(true);
  const [renderCap, setRenderCap] = useState(100);
  const [revisionCap, setRevisionCap] = useState(50);

  const [cepInput, setCepInput] = useState("");
  const [cnpjInput, setCnpjInput] = useState("");
  const [lookupResult, setLookupResult] = useState<string | null>(null);
  const [manualFallbackActive, setManualFallbackActive] = useState(false);

  const [priceFormat, setPriceFormat] = useState<ContentFormat>("REEL");
  const [priceReais, setPriceReais] = useState("450.00");
  const [priceEffective, setPriceEffective] = useState("2026-12-01");

  const [consentType, setConsentType] = useState<LgpdConsentType>("IMAGE_AND_VOICE");
  const [consentResponsible, setConsentResponsible] = useState("");
  const [consentTerms, setConsentTerms] = useState("v1.0");

  const [uploadFilename, setUploadFilename] = useState("previa.mp4");
  const [uploadRetention, setUploadRetention] = useState<RetentionClass>("PREVIEW_30D");

  const [connectorProvider, setConnectorProvider] = useState<"GOOGLE_DRIVE" | "ONEDRIVE">(
    "GOOGLE_DRIVE",
  );
  const [connectorFolderId, setConnectorFolderId] = useState("");
  const [offboardReason, setOffboardReason] = useState("");

  const loadBrandData = useCallback(async (token: string, brandId: string) => {
    try {
      const [rawPresets, rawSettings, rawBudget, rawConsents] = await Promise.all([
        apiFetch<Parameters<typeof mapPresetPayload>[0][]>("/api/v1/clients-brands/presets", {
          accessToken: token,
          skipBrandHeader: true,
        }),
        apiFetch<Parameters<typeof mapBrandSettingsPayload>[0]>(
          `/api/v1/clients-brands/brands/${brandId}`,
          { accessToken: token, brandIdOverride: brandId },
        ),
        apiFetch<Parameters<typeof mapBudgetCapPayload>[0]>(
          `/api/v1/clients-brands/brands/${brandId}/budget-cap`,
          { accessToken: token, brandIdOverride: brandId },
        ),
        apiFetch<Parameters<typeof mapLgpdConsentPayload>[0][]>(
          `/api/v1/clients-brands/brands/${brandId}/lgpd/consents`,
          { accessToken: token, brandIdOverride: brandId },
        ),
      ]);

      setPresets(rawPresets.map(mapPresetPayload));
      const mappedSettings = mapBrandSettingsPayload(rawSettings);
      setSettings(mappedSettings);
      setTimezoneInput(mappedSettings.timezone);
      setTwoPersonReview(mappedSettings.strictFourEyes);
      setRenderCap(mappedSettings.monthlyRenderCap);
      setRevisionCap(mappedSettings.monthlyRevisionCap);
      setBudget(mapBudgetCapPayload(rawBudget));
      setConsents(rawConsents.map(mapLgpdConsentPayload));

      try {
        const rawPrices = await apiFetch<Parameters<typeof mapPricingRulePayload>[0][]>(
          `/api/v1/clients-brands/brands/${brandId}/pricing-rules`,
          { accessToken: token, brandIdOverride: brandId },
        );
        setPricingRules(rawPrices.map(mapPricingRulePayload));
      } catch {
        setPricingRules([]);
      }

      try {
        const rawInt = await apiFetch<Parameters<typeof mapIntegrationPayload>[0][]>(
          `/api/v1/clients-brands/brands/${brandId}/integrations`,
          { accessToken: token, brandIdOverride: brandId },
        );
        setIntegrations(rawInt.map(mapIntegrationPayload));
      } catch {
        setIntegrations([]);
      }
    } catch (err) {
      if (err instanceof ApiRequestError && err.mfaSetupRequired) {
        router.replace(err.mfaSetupRequired);
        return;
      }
      setErrorMessage(
        err instanceof ApiRequestError
          ? err.message
          : "Não foi possível carregar os dados da marca.",
      );
    }
  }, [router]);

  useEffect(() => {
    let active = true;
    async function init() {
      const supabase = getSupabaseBrowserClient();
      if (!supabase) {
        if (active) setLoading(false);
        return;
      }
      const { data } = await supabase.auth.getSession();
      const token = data.session?.access_token ?? null;
      if (!token) {
        router.replace("/acesso");
        return;
      }
      try {
        const rawMe = await apiFetch<Parameters<typeof mapSessionPayload>[0]>(
          "/api/v1/auth/me",
          { accessToken: token, skipBrandHeader: true },
        );
        const mapped = mapSessionPayload(rawMe);
        if (!active) return;
        setSession(mapped);
        setAccessToken(token);
        setAvailableBrands(mapped.brands);
        const targetBrandId = activeBrand?.id ?? mapped.brands[0]?.id ?? null;
        if (targetBrandId) {
          await loadBrandData(token, targetBrandId);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, [activeBrand?.id, loadBrandData, router, setAvailableBrands]);

  const activeBrandId = settings?.id ?? activeBrand?.id ?? null;

  function applyPreset(code: string) {
    setSelectedPreset(code);
    const preset = presets.find((p) => p.code === code);
    if (!preset) return;
    setRenderCap(preset.monthlyRenderCap);
    setRevisionCap(preset.monthlyRevisionCap);
    setFeedback(`Sugestões do ramo "${preset.label}" aplicadas ao formulário.`);
  }

  async function handleSaveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !activeBrandId) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      const body = buildBrandUpdateWirePayload({
        timezone: timezoneInput.trim(),
        strictFourEyes: twoPersonReview,
        monthlyRenderCap: Number(renderCap),
        monthlyRevisionCap: Number(revisionCap),
        industrySegment: selectedPreset || undefined,
      });
      await apiFetch(`/api/v1/clients-brands/brands/${activeBrandId}`, {
        method: "PATCH",
        accessToken,
        brandIdOverride: activeBrandId,
        body: JSON.stringify(body),
      });
      setFeedback("Configurações da marca atualizadas com sucesso.");
      await loadBrandData(accessToken, activeBrandId);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao salvar configurações.",
      );
    }
  }

  async function handleLookupPublic(kind: "cep" | "cnpj") {
    if (!accessToken) return;
    setLookupResult(null);
    setManualFallbackActive(false);
    try {
      const path =
        kind === "cep"
          ? `/api/v1/public-data/cep/${encodeURIComponent(cepInput.trim())}`
          : `/api/v1/public-data/cnpj/${encodeURIComponent(cnpjInput.trim())}`;
      const raw = await apiFetch<
        Parameters<typeof mapPublicLookupPayload<Record<string, unknown>>>[0]
      >(path, {
        accessToken,
        brandIdOverride: activeBrandId,
      });
      const res = mapPublicLookupPayload<Record<string, unknown>>(raw);
      if (res.manualFallback || !res.data) {
        setManualFallbackActive(true);
        return;
      }
      setLookupResult(
        kind === "cep"
          ? `CEP localizado (${res.provider}): ${String(res.data.city_name ?? "")} - ${String(res.data.state_uf ?? "")}`
          : `CNPJ localizado (${res.provider}): ${String(res.data.legal_name ?? "")}`,
      );
    } catch {
      setManualFallbackActive(true);
    }
  }

  async function handleSavePricing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !activeBrandId) return;
    setErrorMessage(null);
    setFeedback(null);
    const cents = Math.round(Number(priceReais.replace(",", ".")) * 100);
    try {
      await apiFetch(`/api/v1/clients-brands/brands/${activeBrandId}/pricing-rules`, {
        method: "POST",
        accessToken,
        brandIdOverride: activeBrandId,
        body: JSON.stringify(
          buildPricingRuleWirePayload({
            format: priceFormat,
            unitPriceCents: cents,
            effectiveFrom: priceEffective,
          }),
        ),
      });
      setFeedback("Regra de preço salva para futuros fechamentos.");
      await loadBrandData(accessToken, activeBrandId);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao salvar preço.");
    }
  }

  async function handleSaveConsent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !activeBrandId) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/clients-brands/brands/${activeBrandId}/lgpd/consents`, {
        method: "POST",
        accessToken,
        brandIdOverride: activeBrandId,
        body: JSON.stringify({
          consent_type: consentType,
          responsible_name: consentResponsible.trim(),
          terms_version: consentTerms.trim(),
        }),
      });
      setConsentResponsible("");
      setFeedback("Consentimento LGPD registrado com data, hora e IP.");
      await loadBrandData(accessToken, activeBrandId);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao registrar consentimento.",
      );
    }
  }

  async function handlePresignUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !activeBrandId) return;
    setErrorMessage(null);
    try {
      const raw = await apiFetch<Parameters<typeof mapPresignedUploadPayload>[0]>(
        `/api/v1/clients-brands/brands/${activeBrandId}/uploads/presign`,
        {
          method: "POST",
          accessToken,
          brandIdOverride: activeBrandId,
          body: JSON.stringify({
            filename: uploadFilename.trim(),
            content_type: "application/octet-stream",
            retention_class: uploadRetention,
            ttl_seconds: 600,
          }),
        },
      );
      setLastUpload(mapPresignedUploadPayload(raw));
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao gerar link de upload.",
      );
    }
  }

  async function handleSaveConnector(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !activeBrandId) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/clients-brands/brands/${activeBrandId}/integrations`, {
        method: "POST",
        accessToken,
        brandIdOverride: activeBrandId,
        body: JSON.stringify(
          buildIntegrationWirePayload({
            provider: connectorProvider,
            accessMode: "READ_ONLY",
            scopedFolderId: connectorFolderId.trim(),
          }),
        ),
      });
      setConnectorFolderId("");
      setFeedback("Conector configurado em modo somente leitura.");
      await loadBrandData(accessToken, activeBrandId);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao configurar conector.",
      );
    }
  }

  async function handleConfirmOffboard() {
    offboardDialogRef.current?.close();
    if (!accessToken || !activeBrandId) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/clients-brands/brands/${activeBrandId}/offboard`, {
        method: "POST",
        accessToken,
        brandIdOverride: activeBrandId,
        body: JSON.stringify({ reason: offboardReason.trim() }),
      });
      setOffboardReason("");
      setFeedback("Marca encerrada com preservação integral da auditoria e extratos.");
      await loadBrandData(accessToken, activeBrandId);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Falha ao encerrar marca.",
      );
    }
  }

  const tabs: { id: BrandTab; label: string; icon: typeof Building2 }[] = [
    { id: "config", label: "Configuração", icon: Building2 },
    { id: "pricing", label: "Preços", icon: DollarSign },
    { id: "lgpd", label: "LGPD", icon: ShieldCheck },
    { id: "files", label: "Arquivos & Conectores", icon: FolderOpen },
    { id: "offboard", label: "Encerramento", icon: AlertTriangle },
  ];

  return (
    <AppShell
      userId={session?.userId}
      userName={session?.fullName}
      isPlatformAdmin={session?.isPlatformAdmin}
      twoFactorActive={session?.twoFactorActive}
      accessToken={accessToken}
    >
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {CLIENTS_BRANDS_COPY.pageTitle}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{CLIENTS_BRANDS_COPY.pageSubtitle}</p>
      </div>

      {feedback && (
        <div
          role="status"
          className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          {feedback}
        </div>
      )}
      {errorMessage && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {errorMessage}
        </div>
      )}

      <div
        role="tablist"
        aria-label="Seções de Clientes e Marcas"
        className="mb-6 flex flex-wrap gap-2 border-b border-slate-200 pb-3"
      >
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            role="tab"
            type="button"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition ${
              tab === id
                ? "bg-slate-900 text-white"
                : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100"
            }`}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="py-10 text-center text-sm text-slate-500">Carregando marca...</p>
      ) : !activeBrandId ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-600">
          Selecione uma marca ativa no topo da página ou configure o ambiente local para visualizar
          os controles.
        </div>
      ) : (
        <>
          {tab === "config" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 bg-white p-6">
                <h2 className="text-base font-semibold text-slate-900">
                  Parâmetros da marca
                </h2>
                <form onSubmit={handleSaveSettings} className="mt-4 space-y-4">
                  <div className="flex flex-col gap-1">
                    <label htmlFor="preset-select" className="text-xs font-medium text-slate-700">
                      {CLIENTS_BRANDS_COPY.presetLabel}
                    </label>
                    <select
                      id="preset-select"
                      value={selectedPreset}
                      onChange={(e) => applyPreset(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="">Selecionar ramo sugerido</option>
                      {presets.map((p) => (
                        <option key={p.code} value={p.code}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="flex flex-col gap-1">
                    <label htmlFor="brand-tz" className="text-xs font-medium text-slate-700">
                      {CLIENTS_BRANDS_COPY.timezoneLabel}
                    </label>
                    <input
                      id="brand-tz"
                      type="text"
                      value={timezoneInput}
                      onChange={(e) => setTimezoneInput(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>

                  <label className="flex items-start gap-2.5 text-sm">
                    <input
                      type="checkbox"
                      checked={twoPersonReview}
                      onChange={(e) => setTwoPersonReview(e.target.checked)}
                      className="mt-1 h-4 w-4 rounded border-slate-300"
                    />
                    <span>
                      <strong className="block text-slate-900">
                        {CLIENTS_BRANDS_COPY.twoPersonReviewLabel}
                      </strong>
                      <span className="text-xs text-slate-500">
                        {CLIENTS_BRANDS_COPY.twoPersonReviewHint}
                      </span>
                    </span>
                  </label>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="flex flex-col gap-1">
                      <label htmlFor="render-cap" className="text-xs font-medium text-slate-700">
                        Teto mensal de renders
                      </label>
                      <input
                        id="render-cap"
                        type="number"
                        min={0}
                        value={renderCap}
                        onChange={(e) => setRenderCap(Number(e.target.value))}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="flex flex-col gap-1">
                      <label htmlFor="rev-cap" className="text-xs font-medium text-slate-700">
                        Teto mensal de refações
                      </label>
                      <input
                        id="rev-cap"
                        type="number"
                        min={0}
                        value={revisionCap}
                        onChange={(e) => setRevisionCap(Number(e.target.value))}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                  </div>

                  <button
                    type="submit"
                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                  >
                    Salvar parâmetros
                  </button>
                </form>
              </section>

              <div className="space-y-6">
                <section className="rounded-2xl border border-slate-200 bg-white p-6">
                  <h2 className="text-base font-semibold text-slate-900">
                    {CLIENTS_BRANDS_COPY.budgetCapTitle}
                  </h2>
                  {budget && (
                    <div className="mt-4 space-y-4 text-sm">
                      <div>
                        <div className="flex justify-between text-xs text-slate-600">
                          <span>Renders pagos ({budget.usageMonth})</span>
                          <span>
                            {budget.paidRendersCount}/{budget.paidRendersLimit} (
                            {budget.paidRendersPct}%)
                          </span>
                        </div>
                        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full ${
                              budget.paidRendersPct >= 100
                                ? "bg-red-600"
                                : budget.paidRendersPct >= 80
                                  ? "bg-amber-500"
                                  : "bg-teal-600"
                            }`}
                            style={{ width: `${Math.min(100, budget.paidRendersPct)}%` }}
                          />
                        </div>
                      </div>
                      <div>
                        <div className="flex justify-between text-xs text-slate-600">
                          <span>Refações ({budget.usageMonth})</span>
                          <span>
                            {budget.revisionsCount}/{budget.revisionsLimit} ({budget.revisionsPct}%)
                          </span>
                        </div>
                        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full ${
                              budget.revisionsPct >= 100
                                ? "bg-red-600"
                                : budget.revisionsPct >= 80
                                  ? "bg-amber-500"
                                  : "bg-teal-600"
                            }`}
                            style={{ width: `${Math.min(100, budget.revisionsPct)}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  )}
                </section>

                <section className="rounded-2xl border border-slate-200 bg-white p-6">
                  <h2 className="text-base font-semibold text-slate-900">
                    Consulta pública (CNPJ / CEP)
                  </h2>
                  <div className="mt-4 space-y-3">
                    <div className="flex gap-2">
                      <input
                        type="text"
                        aria-label="CNPJ para consulta"
                        placeholder="CNPJ alfanumérico (14)"
                        value={cnpjInput}
                        onChange={(e) => setCnpjInput(e.target.value)}
                        className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                      <button
                        type="button"
                        onClick={() => handleLookupPublic("cnpj")}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50"
                      >
                        Buscar CNPJ
                      </button>
                    </div>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        aria-label="CEP para consulta"
                        placeholder="CEP (8 dígitos)"
                        value={cepInput}
                        onChange={(e) => setCepInput(e.target.value)}
                        className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                      <button
                        type="button"
                        onClick={() => handleLookupPublic("cep")}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50"
                      >
                        Buscar CEP
                      </button>
                    </div>
                    {lookupResult && (
                      <p className="text-xs font-medium text-emerald-700">{lookupResult}</p>
                    )}
                    {manualFallbackActive && (
                      <p role="status" className="text-xs text-amber-800">
                        {CLIENTS_BRANDS_COPY.manualFallbackNotice}
                      </p>
                    )}
                  </div>
                </section>
              </div>
            </div>
          )}

          {tab === "pricing" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6">
              <h2 className="text-base font-semibold text-slate-900">
                {CLIENTS_BRANDS_COPY.pricingTitle}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {CLIENTS_BRANDS_COPY.pricingSnapshotNotice}
              </p>
              <form
                onSubmit={handleSavePricing}
                className="mt-4 flex flex-wrap items-end gap-3"
              >
                <div className="flex flex-col gap-1">
                  <label htmlFor="price-fmt" className="text-xs font-medium text-slate-700">
                    Formato
                  </label>
                  <select
                    id="price-fmt"
                    value={priceFormat}
                    onChange={(e) => setPriceFormat(e.target.value as ContentFormat)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="REEL">Reel</option>
                    <option value="CAROUSEL">Carrossel</option>
                    <option value="IMAGE">Imagem</option>
                    <option value="STORY">Story</option>
                  </select>
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="price-val" className="text-xs font-medium text-slate-700">
                    Valor unitário (R$)
                  </label>
                  <input
                    id="price-val"
                    type="text"
                    required
                    value={priceReais}
                    onChange={(e) => setPriceReais(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor="price-date" className="text-xs font-medium text-slate-700">
                    Vigência
                  </label>
                  <input
                    id="price-date"
                    type="date"
                    required
                    value={priceEffective}
                    onChange={(e) => setPriceEffective(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                >
                  Salvar regra
                </button>
              </form>

              <ul className="mt-6 divide-y divide-slate-100 text-sm">
                {pricingRules.map((rule) => (
                  <li key={rule.id} className="flex items-center justify-between py-2.5">
                    <span className="font-medium text-slate-900">{rule.formatLabel}</span>
                    <span className="text-slate-600">
                      R$ {(rule.unitPriceCents / 100).toFixed(2)} • a partir de{" "}
                      {rule.effectiveFrom}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {tab === "lgpd" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6">
              <h2 className="text-base font-semibold text-slate-900">
                {CLIENTS_BRANDS_COPY.lgpdTitle}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {CLIENTS_BRANDS_COPY.lgpdPreservationNotice}
              </p>
              <form
                onSubmit={handleSaveConsent}
                className="mt-4 flex flex-wrap items-end gap-3"
              >
                <div className="flex flex-col gap-1">
                  <label htmlFor="lgpd-type" className="text-xs font-medium text-slate-700">
                    Tipo de aceite
                  </label>
                  <select
                    id="lgpd-type"
                    value={consentType}
                    onChange={(e) => setConsentType(e.target.value as LgpdConsentType)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="IMAGE_AND_VOICE">Uso de Imagem e Voz</option>
                    <option value="IMAGE">Uso de Imagem</option>
                    <option value="VOICE">Uso de Voz</option>
                  </select>
                </div>
                <div className="flex min-w-52 flex-1 flex-col gap-1">
                  <label htmlFor="lgpd-resp" className="text-xs font-medium text-slate-700">
                    Responsável legal
                  </label>
                  <input
                    id="lgpd-resp"
                    type="text"
                    required
                    value={consentResponsible}
                    onChange={(e) => setConsentResponsible(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="flex w-28 flex-col gap-1">
                  <label htmlFor="lgpd-ver" className="text-xs font-medium text-slate-700">
                    Termo
                  </label>
                  <input
                    id="lgpd-ver"
                    type="text"
                    required
                    value={consentTerms}
                    onChange={(e) => setConsentTerms(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
                >
                  Registrar aceite
                </button>
              </form>

              <ul className="mt-6 divide-y divide-slate-100 text-sm">
                {consents.map((c) => (
                  <li key={c.id} className="flex items-center justify-between py-2.5">
                    <div>
                      <p className="font-medium text-slate-900">{c.consentTypeLabel}</p>
                      <p className="text-xs text-slate-500">
                        {c.responsibleName} • Termo {c.termsVersion} • IP {c.ipAddress}
                      </p>
                    </div>
                    <span className="text-xs text-slate-500">
                      {new Date(c.acceptedAt).toLocaleString("pt-BR")}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {tab === "files" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 bg-white p-6">
                <div className="mb-3 flex items-center gap-2">
                  <Upload className="h-4 w-4 text-slate-700" aria-hidden="true" />
                  <h2 className="text-base font-semibold text-slate-900">
                    {CLIENTS_BRANDS_COPY.uploadsTitle}
                  </h2>
                </div>
                <form onSubmit={handlePresignUpload} className="space-y-3">
                  <input
                    type="text"
                    aria-label="Nome do arquivo"
                    required
                    value={uploadFilename}
                    onChange={(e) => setUploadFilename(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <select
                    aria-label="Classe de retenção"
                    value={uploadRetention}
                    onChange={(e) => setUploadRetention(e.target.value as RetentionClass)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="PREVIEW_30D">Prévias (30 dias)</option>
                    <option value="RAW_INPUT_90D_POST_PUB">
                      Brutos de entrada (90 dias após publicação)
                    </option>
                    <option value="FINAL_PACKAGE_24M">Pacotes finais (24 meses)</option>
                  </select>
                  <button
                    type="submit"
                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                  >
                    Gerar link temporário (10 min)
                  </button>
                </form>
                {lastUpload && (
                  <div className="mt-4 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                    <p className="font-semibold">
                      Retenção: {mapRetentionClassLabel(lastUpload.retentionClass)}
                    </p>
                    <p className="mt-1 break-all font-mono">{lastUpload.r2Key}</p>
                  </div>
                )}
              </section>

              <section className="rounded-2xl border border-slate-200 bg-white p-6">
                <h2 className="text-base font-semibold text-slate-900">
                  {CLIENTS_BRANDS_COPY.integrationsTitle}
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  {CLIENTS_BRANDS_COPY.integrationsReadOnlyNotice}
                </p>
                <form onSubmit={handleSaveConnector} className="mt-4 space-y-3">
                  <select
                    aria-label="Provedor de pasta"
                    value={connectorProvider}
                    onChange={(e) =>
                      setConnectorProvider(e.target.value as "GOOGLE_DRIVE" | "ONEDRIVE")
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="GOOGLE_DRIVE">Google Drive (Somente Leitura)</option>
                    <option value="ONEDRIVE">OneDrive (Somente Leitura)</option>
                  </select>
                  <input
                    type="text"
                    aria-label="Identificador da pasta"
                    required
                    placeholder="Identificador da pasta da marca"
                    value={connectorFolderId}
                    onChange={(e) => setConnectorFolderId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
                  >
                    Vincular pasta
                  </button>
                </form>
                <ul className="mt-5 divide-y divide-slate-100 text-sm">
                  {integrations.map((item) => (
                    <li key={item.id} className="flex items-center justify-between py-2">
                      <div>
                        <p className="font-medium text-slate-900">{item.providerLabel}</p>
                        <p className="text-xs text-slate-500">
                          Pasta: {item.scopedFolderId || "—"} • {item.status}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          )}

          {tab === "offboard" && (
            <section className="max-w-xl rounded-2xl border border-red-200 bg-white p-6">
              <div className="mb-3 flex items-center gap-2 text-red-700">
                <AlertTriangle className="h-5 w-5" aria-hidden="true" />
                <h2 className="text-base font-semibold">{CLIENTS_BRANDS_COPY.offboardTitle}</h2>
              </div>
              <p className="mb-5 text-sm text-slate-600">{CLIENTS_BRANDS_COPY.offboardWarning}</p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  offboardDialogRef.current?.showModal();
                }}
                className="space-y-4"
              >
                <div className="flex flex-col gap-1">
                  <label htmlFor="offboard-reason" className="text-xs font-medium text-slate-700">
                    Motivo do encerramento
                  </label>
                  <input
                    id="offboard-reason"
                    type="text"
                    required
                    minLength={5}
                    value={offboardReason}
                    onChange={(e) => setOffboardReason(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800"
                >
                  Encerrar marca
                </button>
              </form>
            </section>
          )}
        </>
      )}

      <dialog
        ref={offboardDialogRef}
        aria-labelledby="offboard-dialog-title"
        className="m-auto w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl"
      >
        <h2 id="offboard-dialog-title" className="text-lg font-bold text-slate-900">
          {CLIENTS_BRANDS_COPY.offboardConfirmLabel}
        </h2>
        <p className="mt-2 text-sm text-slate-600">{CLIENTS_BRANDS_COPY.offboardWarning}</p>
        <div className="mt-6 flex justify-end gap-3">
          <button
            type="button"
            autoFocus
            onClick={() => offboardDialogRef.current?.close()}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleConfirmOffboard}
            className="rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800"
          >
            Confirmar encerramento
          </button>
        </div>
      </dialog>
    </AppShell>
  );
}
