"use client";

import {
  mapBrandStatusLabel,
  mapSessionPayload,
  MFA_ONBOARDING_PATH,
  SECURITY_COPY,
  type BrandSummary,
  type SessionSnapshot,
} from "@gadap/shared";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Building2, Clock, ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch, ApiRequestError } from "@/lib/brand/api-client";
import { useBrandStore } from "@/lib/brand/brand-store";
import { switchBrand } from "@/lib/brand/switch-brand";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

export default function SelectBrandPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const setAvailableBrands = useBrandStore((state) => state.setAvailableBrands);

  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function loadSession() {
      const supabase = getSupabaseBrowserClient();
      if (!supabase) {
        if (active) {
          setLoading(false);
        }
        return;
      }

      const { data: sessionData } = await supabase.auth.getSession();
      const token = sessionData.session?.access_token ?? null;
      if (!token) {
        if (active) {
          router.replace("/acesso");
        }
        return;
      }
      if (active) {
        setAccessToken(token);
      }

      try {
        const raw = await apiFetch<Parameters<typeof mapSessionPayload>[0]>(
          "/api/v1/auth/me",
          {
            accessToken: token,
            skipBrandHeader: true,
          },
        );
        const mapped = mapSessionPayload(raw);
        if (!active) {
          return;
        }
        if (mapped.requiresTwoFactorOnboarding) {
          router.replace(MFA_ONBOARDING_PATH);
          return;
        }
        setSession(mapped);
        setAvailableBrands(mapped.brands);
      } catch (err) {
        if (err instanceof ApiRequestError && err.mfaSetupRequired) {
          router.replace(err.mfaSetupRequired);
          return;
        }
        if (active) {
          setErrorMessage("Não foi possível carregar as marcas disponíveis agora.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadSession();
    return () => {
      active = false;
    };
  }, [router, setAvailableBrands]);

  async function handleSelectBrand(brand: BrandSummary) {
    setErrorMessage(null);
    await switchBrand({ nextBrand: brand, queryClient, router, accessToken });
    setStatusMessage(`${SECURITY_COPY.brandSwitchSuccess} (${brand.displayName})`);
  }

  return (
    <AppShell
      userId={session?.userId}
      userName={session?.fullName}
      isPlatformAdmin={session?.isPlatformAdmin}
      twoFactorActive={session?.twoFactorActive}
      accessToken={accessToken}
    >
      <div className="mb-8">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Seleção de Marca
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Escolha a marca ativa para isolar consultas, notificações, buscas e rascunhos da sua sessão.
        </p>
      </div>

      {statusMessage && (
        <div
          role="status"
          className="mb-6 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          {statusMessage}
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {errorMessage}
        </div>
      )}

      {loading ? (
        <p className="py-12 text-center text-sm text-slate-500">Carregando marcas...</p>
      ) : session && session.brands.length > 0 ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {session.brands.map((brand) => {
            const isSelected = activeBrand?.id === brand.id;
            return (
              <article
                key={brand.id}
                className={`flex flex-col justify-between rounded-2xl border bg-white p-6 shadow-xs transition ${
                  isSelected
                    ? "border-teal-600 ring-2 ring-teal-100"
                    : "border-slate-200 hover:border-slate-300"
                }`}
              >
                <div>
                  <div className="mb-4 flex items-center justify-between">
                    <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-700">
                      <Building2 className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {mapBrandStatusLabel(brand.status)}
                    </span>
                  </div>
                  <h2 className="text-lg font-semibold text-slate-900">{brand.displayName}</h2>
                  <p className="mt-1 text-xs text-slate-500">{brand.roleLabel}</p>
                  <div className="mt-4 flex flex-wrap gap-3 text-xs text-slate-600">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                      {brand.timezone}
                    </span>
                    {brand.strictFourEyes && (
                      <span className="inline-flex items-center gap-1 text-teal-700">
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        Revisão por duas pessoas distintas
                      </span>
                    )}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => handleSelectBrand(brand)}
                  className={`mt-6 inline-flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
                    isSelected
                      ? "bg-teal-700 text-white hover:bg-teal-800"
                      : "bg-slate-900 text-white hover:bg-slate-800"
                  }`}
                >
                  {isSelected ? "Marca ativa" : "Ativar marca"}
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Building2 className="mx-auto h-10 w-10 text-slate-400" aria-hidden="true" />
          <h2 className="mt-3 text-base font-semibold text-slate-900">
            Nenhuma marca vinculada no momento
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Aguarde o convite da administração para acessar uma marca ou conecte seu ambiente local.
          </p>
        </div>
      )}
    </AppShell>
  );
}
