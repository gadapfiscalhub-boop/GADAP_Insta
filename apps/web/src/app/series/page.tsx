"use client";

import {
  mapEpisodePayload,
  mapSeasonPayload,
  mapSessionPayload,
  SERIES_COPY,
  type EpisodeRecord,
  type SeasonRecord,
  type SessionSnapshot,
} from "@gadap/shared";
import { AlertTriangle, Layers, ListOrdered } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch, ApiRequestError } from "@/lib/brand/api-client";
import { useBrandStore } from "@/lib/brand/brand-store";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

export default function SeriesPage() {
  const router = useRouter();
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const setAvailableBrands = useBrandStore((state) => state.setAvailableBrands);

  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [seasons, setSeasons] = useState<SeasonRecord[]>([]);
  const [selectedSeason, setSelectedSeason] = useState<SeasonRecord | null>(null);
  const [episodes, setEpisodes] = useState<EpisodeRecord[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [seasonTitle, setSeasonTitle] = useState("");
  const [seasonBible, setSeasonBible] = useState("");
  const [epNumber, setEpNumber] = useState(1);
  const [epTitle, setEpTitle] = useState("");
  const [epRecap, setEpRecap] = useState("");
  const [epCliff, setEpCliff] = useState("");

  const loadSeasons = useCallback(async (token: string, brandId: string) => {
    try {
      const raw = await apiFetch<Parameters<typeof mapSeasonPayload>[0][]>(
        "/api/v1/series/seasons",
        { accessToken: token, brandIdOverride: brandId },
      );
      const mapped = raw.map(mapSeasonPayload);
      setSeasons(mapped);
      if (mapped[0]) {
        setSelectedSeason((prev) => prev ?? mapped[0] ?? null);
      }
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao carregar séries.");
    }
  }, []);

  const loadEpisodes = useCallback(async (token: string, brandId: string, seasonId: string) => {
    const raw = await apiFetch<Parameters<typeof mapEpisodePayload>[0][]>(
      `/api/v1/series/seasons/${seasonId}/episodes`,
      { accessToken: token, brandIdOverride: brandId },
    );
    setEpisodes(raw.map(mapEpisodePayload));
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
          await loadSeasons(token, brandId);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, [activeBrand?.id, loadSeasons, router, setAvailableBrands]);

  const brandId = activeBrand?.id ?? session?.brands[0]?.id ?? null;

  useEffect(() => {
    if (accessToken && brandId && selectedSeason) {
      void loadEpisodes(accessToken, brandId, selectedSeason.id);
    }
  }, [accessToken, brandId, loadEpisodes, selectedSeason]);

  async function handleCreateSeason(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !brandId) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      const raw = await apiFetch<Parameters<typeof mapSeasonPayload>[0]>(
        "/api/v1/series/seasons",
        {
          method: "POST",
          accessToken,
          brandIdOverride: brandId,
          body: JSON.stringify({
            title: seasonTitle.trim(),
            bible_markdown: seasonBible,
            season_number: seasons.length + 1,
          }),
        },
      );
      setSeasonTitle("");
      setSeasonBible("");
      setSelectedSeason(mapSeasonPayload(raw));
      setFeedback("Temporada criada.");
      await loadSeasons(accessToken, brandId);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao criar temporada.");
    }
  }

  async function handleCreateEpisode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !brandId || !selectedSeason) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch(`/api/v1/series/seasons/${selectedSeason.id}/episodes`, {
        method: "POST",
        accessToken,
        brandIdOverride: brandId,
        body: JSON.stringify({
          episode_number: Number(epNumber),
          title: epTitle.trim(),
          recap_text: epRecap,
          cliffhanger_text: epCliff,
        }),
      });
      setEpNumber((n) => n + 1);
      setEpTitle("");
      setEpRecap("");
      setEpCliff("");
      setFeedback("Episódio adicionado à ordem encadeada.");
      await loadEpisodes(accessToken, brandId, selectedSeason.id);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao criar episódio.");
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
          {SERIES_COPY.pageTitle}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{SERIES_COPY.pageSubtitle}</p>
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
        <p className="py-10 text-center text-sm text-slate-500">Carregando séries...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="rounded-2xl border border-slate-200 bg-white p-5">
            <h2 className="mb-3 inline-flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Layers className="h-4 w-4" aria-hidden="true" />
              Nova temporada
            </h2>
            <form onSubmit={handleCreateSeason} className="space-y-3">
              <input
                type="text"
                required
                placeholder="Título da temporada"
                value={seasonTitle}
                onChange={(e) => setSeasonTitle(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <textarea
                rows={3}
                placeholder="Bíblia da temporada (tom, visual, diretrizes)..."
                value={seasonBible}
                onChange={(e) => setSeasonBible(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                className="w-full rounded-lg bg-slate-900 px-3 py-2 text-sm font-semibold text-white"
              >
                Criar temporada
              </button>
            </form>

            <ul className="mt-4 divide-y divide-slate-100 text-sm">
              {seasons.map((s) => (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedSeason(s)}
                    className={`w-full py-2.5 text-left ${
                      selectedSeason?.id === s.id ? "font-semibold text-teal-800" : "text-slate-700"
                    }`}
                  >
                    T{s.seasonNumber} — {s.title}
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <section className="space-y-6 lg:col-span-2">
            {selectedSeason ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-6">
                <h2 className="mb-4 inline-flex items-center gap-2 text-base font-semibold text-slate-900">
                  <ListOrdered className="h-4 w-4" aria-hidden="true" />
                  {SERIES_COPY.chainedOrderTitle} — {selectedSeason.title}
                </h2>
                <form onSubmit={handleCreateEpisode} className="mb-6 grid gap-3 sm:grid-cols-2">
                  <input
                    type="number"
                    min={1}
                    required
                    value={epNumber}
                    onChange={(e) => setEpNumber(Number(e.target.value))}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Título do episódio"
                    value={epTitle}
                    onChange={(e) => setEpTitle(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    placeholder="Resumo de retomada"
                    value={epRecap}
                    onChange={(e) => setEpRecap(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    placeholder="Gancho final"
                    value={epCliff}
                    onChange={(e) => setEpCliff(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white sm:col-span-2"
                  >
                    Adicionar episódio
                  </button>
                </form>

                <ul className="divide-y divide-slate-100 text-sm">
                  {episodes.map((ep) => (
                    <li key={ep.id} className="py-3">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-900">
                          #{ep.chainedPublishOrder} • Ep. {ep.episodeNumber} — {ep.title}
                        </span>
                        <span className="text-xs text-slate-500">v{ep.version}</span>
                      </div>
                      {ep.nextEpisodeAlertActive && (
                        <p className="mt-1 inline-flex items-center gap-1 rounded bg-amber-50 px-2 py-1 text-xs text-amber-800">
                          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                          {ep.nextEpisodeAlertReason || SERIES_COPY.nextEpisodeAlertBanner}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-500">
                Crie ou selecione uma temporada para gerenciar os episódios.
              </div>
            )}
          </section>
        </div>
      )}
    </AppShell>
  );
}
