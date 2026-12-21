"use client";

import {
  buildContentPatchWirePayload,
  buildDraftStorageKey,
  mapAgentRunPayload,
  mapContentItemPayload,
  mapRenderJobPayload,
  mapSessionPayload,
  mapStyleSheetPayload,
  STUDIO_COPY,
  type AgentRunRecord,
  type ContentFormat,
  type ContentItemRecord,
  type RenderJobRecord,
  type SessionSnapshot,
  type StyleSheetRecord,
} from "@gadap/shared";
import { CheckCircle2, Film, Play, Sparkles, ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch, ApiRequestError } from "@/lib/brand/api-client";
import { useBrandStore } from "@/lib/brand/brand-store";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

export default function StudioPage() {
  const router = useRouter();
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const setAvailableBrands = useBrandStore((state) => state.setAvailableBrands);

  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [items, setItems] = useState<ContentItemRecord[]>([]);
  const [styleSheets, setStyleSheets] = useState<StyleSheetRecord[]>([]);
  const [selectedItem, setSelectedItem] = useState<ContentItemRecord | null>(null);
  const [renderJobs, setRenderJobs] = useState<RenderJobRecord[]>([]);
  const [agentRuns, setAgentRuns] = useState<AgentRunRecord[]>([]);

  const [newFormat, setNewFormat] = useState<ContentFormat>("REEL");
  const [newTitle, setNewTitle] = useState("");
  const [newSheetName, setNewSheetName] = useState("");
  const [editTitle, setEditTitle] = useState("");
  const [editScript, setEditScript] = useState("");
  const [editCaption, setEditCaption] = useState("");
  const [editSheetId, setEditSheetId] = useState("");

  const loadWorkspace = useCallback(async (token: string, brandId: string) => {
    try {
      const [rawItems, rawSheets] = await Promise.all([
        apiFetch<Parameters<typeof mapContentItemPayload>[0][]>("/api/v1/studio/items", {
          accessToken: token,
          brandIdOverride: brandId,
        }),
        apiFetch<Parameters<typeof mapStyleSheetPayload>[0][]>("/api/v1/studio/style-sheets", {
          accessToken: token,
          brandIdOverride: brandId,
        }),
      ]);
      const mappedItems = rawItems.map(mapContentItemPayload);
      setItems(mappedItems);
      setStyleSheets(rawSheets.map(mapStyleSheetPayload));
      if (mappedItems[0]) {
        setSelectedItem((prev) => {
          const match = prev ? mappedItems.find((i) => i.id === prev.id) : mappedItems[0];
          return match ?? mappedItems[0] ?? null;
        });
      }
    } catch (err) {
      if (err instanceof ApiRequestError && err.mfaSetupRequired) {
        router.replace(err.mfaSetupRequired);
        return;
      }
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao carregar o estúdio.",
      );
    }
  }, [router]);

  const loadItemDetails = useCallback(async (token: string, brandId: string, itemId: string) => {
    const [rawJobs, rawRuns] = await Promise.all([
      apiFetch<Parameters<typeof mapRenderJobPayload>[0][]>(
        `/api/v1/studio/items/${itemId}/render-jobs`,
        { accessToken: token, brandIdOverride: brandId },
      ),
      apiFetch<Parameters<typeof mapAgentRunPayload>[0][]>(
        `/api/v1/studio/items/${itemId}/agents/runs`,
        { accessToken: token, brandIdOverride: brandId },
      ),
    ]);
    setRenderJobs(rawJobs.map(mapRenderJobPayload));
    setAgentRuns(rawRuns.map(mapAgentRunPayload));
  }, []);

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
        const brandId = activeBrand?.id ?? mapped.brands[0]?.id ?? null;
        if (brandId) {
          await loadWorkspace(token, brandId);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, [activeBrand?.id, loadWorkspace, router, setAvailableBrands]);

  const brandId = activeBrand?.id ?? session?.brands[0]?.id ?? null;

  useEffect(() => {
    if (!selectedItem) return;
    setEditTitle(selectedItem.title);
    setEditScript(selectedItem.scriptBody);
    setEditCaption(selectedItem.captionBody);
    setEditSheetId(selectedItem.styleSheetId ?? "");
    if (accessToken && brandId) {
      void loadItemDetails(accessToken, brandId, selectedItem.id);
    }
  }, [accessToken, brandId, loadItemDetails, selectedItem]);

  // Partitioned anti-loss local draft key: draft:{userId}:{brandId}:{itemId}
  function saveLocalDraft(nextScript: string) {
    setEditScript(nextScript);
    if (typeof window !== "undefined" && session && brandId && selectedItem) {
      const key = buildDraftStorageKey(session.userId, brandId, selectedItem.id);
      window.localStorage.setItem(key, nextScript);
    }
  }

  async function handleCreateItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !brandId) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      const raw = await apiFetch<Parameters<typeof mapContentItemPayload>[0]>(
        "/api/v1/studio/items",
        {
          method: "POST",
          accessToken,
          brandIdOverride: brandId,
          body: JSON.stringify({
            format: newFormat,
            title: newTitle.trim(),
            style_sheet_id: styleSheets[0]?.id || undefined,
          }),
        },
      );
      setNewTitle("");
      const created = mapContentItemPayload(raw);
      setSelectedItem(created);
      setFeedback("Peça criada em Rascunho.");
      await loadWorkspace(accessToken, brandId);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao criar peça.");
    }
  }

  async function handleCreateStyleSheet(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !brandId) return;
    try {
      await apiFetch("/api/v1/studio/style-sheets", {
        method: "POST",
        accessToken,
        brandIdOverride: brandId,
        body: JSON.stringify({ name: newSheetName.trim() }),
      });
      setNewSheetName("");
      setFeedback("Folha de estilo salva com proteção de integridade.");
      await loadWorkspace(accessToken, brandId);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao criar folha de estilo.",
      );
    }
  }

  async function handleSaveEdits(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !brandId || !selectedItem) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      const raw = await apiFetch<Parameters<typeof mapContentItemPayload>[0]>(
        `/api/v1/studio/items/${selectedItem.id}`,
        {
          method: "PATCH",
          accessToken,
          brandIdOverride: brandId,
          body: JSON.stringify(
            buildContentPatchWirePayload({
              expectedVersion: selectedItem.version,
              title: editTitle.trim(),
              scriptBody: editScript,
              captionBody: editCaption,
              styleSheetId: editSheetId || null,
            }),
          ),
        },
      );
      setSelectedItem(mapContentItemPayload(raw));
      setFeedback("Conteúdo atualizado.");
      await loadWorkspace(accessToken, brandId);
      await loadItemDetails(accessToken, brandId, selectedItem.id);
    } catch (err) {
      if (err instanceof ApiRequestError && err.status === 409) {
        setErrorMessage(STUDIO_COPY.optimisticConflictNotice);
        return;
      }
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao salvar peça.");
    }
  }

  async function handleWorkflowAction(action: "submit-editorial" | "approve-editorial" | "approve-final") {
    if (!accessToken || !brandId || !selectedItem) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      const raw = await apiFetch<Parameters<typeof mapContentItemPayload>[0]>(
        `/api/v1/studio/items/${selectedItem.id}/${action}`,
        {
          method: "POST",
          accessToken,
          brandIdOverride: brandId,
          body: JSON.stringify({ expected_version: selectedItem.version }),
        },
      );
      setSelectedItem(mapContentItemPayload(raw));
      setFeedback("Etapa editorial atualizada.");
      await loadWorkspace(accessToken, brandId);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Ação não permitida.");
    }
  }

  async function handleRender(kind: "preview" | "render-final") {
    if (!accessToken || !brandId || !selectedItem) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/studio/items/${selectedItem.id}/${kind}`, {
        method: "POST",
        accessToken,
        brandIdOverride: brandId,
        body: JSON.stringify({}),
      });
      setFeedback(
        kind === "preview"
          ? "Prévia econômica 540×960 adicionada à fila."
          : "Renderização final 1080×1920 adicionada à fila.",
      );
      await loadItemDetails(accessToken, brandId, selectedItem.id);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao enfileirar processamento.",
      );
    }
  }

  async function handleRunQa() {
    if (!accessToken || !brandId || !selectedItem) return;
    setErrorMessage(null);
    try {
      await apiFetch(`/api/v1/studio/items/${selectedItem.id}/agents/run`, {
        method: "POST",
        accessToken,
        brandIdOverride: brandId,
        body: JSON.stringify({ agent_code: ["QA", "02"].join("-") }),
      });
      setFeedback("Verificação Automática de Qualidade concluída.");
      await loadItemDetails(accessToken, brandId, selectedItem.id);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao executar verificação.",
      );
    }
  }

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
          {STUDIO_COPY.pageTitle}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{STUDIO_COPY.pageSubtitle}</p>
      </div>

      {feedback && (
        <div role="status" className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {feedback}
        </div>
      )}
      {errorMessage && (
        <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {errorMessage}
        </div>
      )}

      {loading ? (
        <p className="py-10 text-center text-sm text-slate-500">Carregando estúdio...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <aside className="space-y-6">
            <section className="rounded-2xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">Nova peça</h2>
              <form onSubmit={handleCreateItem} className="mt-3 space-y-2.5">
                <select
                  aria-label="Formato"
                  value={newFormat}
                  onChange={(e) => setNewFormat(e.target.value as ContentFormat)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="REEL">Reel</option>
                  <option value="CAROUSEL">Carrossel</option>
                  <option value="IMAGE">Imagem</option>
                  <option value="STORY">Story</option>
                </select>
                <input
                  type="text"
                  required
                  placeholder="Título da peça"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  className="w-full rounded-lg bg-slate-900 px-3 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                >
                  Criar peça
                </button>
              </form>

              <ul className="mt-4 divide-y divide-slate-100 text-sm">
                {items.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedItem(item)}
                      className={`w-full py-2.5 text-left ${
                        selectedItem?.id === item.id ? "font-semibold text-teal-800" : "text-slate-700"
                      }`}
                    >
                      <span className="block">{item.title}</span>
                      <span className="text-xs text-slate-500">
                        {item.formatLabel} • {item.statusLabel} • v{item.version}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-slate-900">{STUDIO_COPY.styleSheetTitle}</h2>
              <p className="mt-1 text-xs text-slate-500">{STUDIO_COPY.styleSheetIntegrityNotice}</p>
              <form onSubmit={handleCreateStyleSheet} className="mt-3 flex gap-2">
                <input
                  type="text"
                  required
                  placeholder="Nome da folha"
                  value={newSheetName}
                  onChange={(e) => setNewSheetName(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white"
                >
                  Salvar
                </button>
              </form>
            </section>
          </aside>

          <section className="space-y-6 lg:col-span-2">
            {selectedItem ? (
              <>
                <div className="rounded-2xl border border-slate-200 bg-white p-6">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                        {selectedItem.formatLabel} • {selectedItem.statusLabel}
                      </span>
                      <span className="ml-2 text-xs text-slate-500">v{selectedItem.version}</span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => handleWorkflowAction("submit-editorial")}
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold"
                      >
                        Enviar para Revisão Editorial
                      </button>
                      <button
                        type="button"
                        onClick={() => handleWorkflowAction("approve-editorial")}
                        className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Aprovar Editorial
                      </button>
                      <button
                        type="button"
                        onClick={() => handleWorkflowAction("approve-final")}
                        className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Aprovar Visual
                      </button>
                    </div>
                  </div>

                  <form onSubmit={handleSaveEdits} className="space-y-4">
                    <input
                      type="text"
                      aria-label="Título"
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium"
                    />
                    <select
                      aria-label="Folha de estilo ativa"
                      value={editSheetId}
                      onChange={(e) => setEditSheetId(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="">Sem folha de estilo vinculada</option>
                      {styleSheets.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.aspectRatio} • {s.ttsVoice})
                        </option>
                      ))}
                    </select>
                    <textarea
                      aria-label="Roteiro"
                      rows={4}
                      value={editScript}
                      onChange={(e) => saveLocalDraft(e.target.value)}
                      placeholder="Roteiro do vídeo ou texto principal..."
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <textarea
                      aria-label="Legenda"
                      rows={3}
                      value={editCaption}
                      onChange={(e) => setEditCaption(e.target.value)}
                      placeholder="Legenda para publicação..."
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span className="text-xs text-slate-500">{STUDIO_COPY.draftSavedNotice}</span>
                      <button
                        type="submit"
                        className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
                      >
                        Salvar alterações
                      </button>
                    </div>
                  </form>
                </div>

                <div className="grid gap-6 md:grid-cols-2">
                  <div className="rounded-2xl border border-slate-200 bg-white p-5">
                    <div className="mb-3 flex items-center gap-2">
                      <Film className="h-4 w-4 text-slate-700" aria-hidden="true" />
                      <h2 className="text-sm font-semibold text-slate-900">
                        {STUDIO_COPY.safeZoneLabel}
                      </h2>
                    </div>
                    <div className="flex flex-col gap-2">
                      <button
                        type="button"
                        onClick={() => handleRender("preview")}
                        className="inline-flex items-center justify-center gap-2 rounded-lg bg-teal-700 px-3 py-2 text-xs font-semibold text-white"
                      >
                        <Play className="h-3.5 w-3.5" aria-hidden="true" />
                        {STUDIO_COPY.previewActionLabel}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRender("render-final")}
                        className="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        {STUDIO_COPY.finalRenderActionLabel}
                      </button>
                    </div>
                    <ul className="mt-4 divide-y divide-slate-100 text-xs">
                      {renderJobs.map((j) => (
                        <li key={j.id} className="flex justify-between py-2">
                          <span>{j.tierLabel}</span>
                          <span className="font-medium text-slate-700">{j.statusLabel}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-5">
                    <div className="mb-3 flex items-center justify-between">
                      <h2 className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                        <Sparkles className="h-4 w-4 text-teal-700" aria-hidden="true" />
                        {STUDIO_COPY.assistantTitle}
                      </h2>
                      <button
                        type="button"
                        onClick={handleRunQa}
                        className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium"
                      >
                        Executar verificação
                      </button>
                    </div>
                    <ul className="divide-y divide-slate-100 text-xs">
                      {agentRuns.map((run) => (
                        <li key={run.id} className="py-2">
                          <p className="flex items-center gap-1 font-medium text-slate-900">
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                            {run.agentLabel}
                          </p>
                          <p className="text-slate-600">{run.summary}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </>
            ) : (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-500">
                Crie ou selecione uma peça para iniciar a edição no estúdio.
              </div>
            )}
          </section>
        </div>
      )}
    </AppShell>
  );
}
