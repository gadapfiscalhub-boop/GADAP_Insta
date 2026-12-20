"use client";

import { MODULE_COPY, SECURITY_COPY } from "@gadap/shared";
import { CheckCircle2, KeyRound } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { apiFetch, ApiRequestError } from "@/lib/brand/api-client";

export default function AcceptInvitePage() {
  const [token, setToken] = useState("");
  const [fullName, setFullName] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [acceptedPath, setAcceptedPath] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const hash = window.location.hash;
    if (hash) {
      const params = new URLSearchParams(hash.replace(/^#/, ""));
      const extracted = params.get("token");
      if (extracted) {
        setToken(extracted);
        // Immediately strip the sensitive token fragment from the address bar
        window.history.replaceState(null, "", window.location.pathname);
      }
    }
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);
    if (!token.trim()) {
      setErrorMessage("Link de convite ausente ou expirado. Solicite um novo convite.");
      return;
    }
    setSubmitting(true);
    try {
      const result = await apiFetch<{
        accepted: boolean;
        next_path: string;
      }>("/api/v1/auth/invites/accept", {
        method: "POST",
        skipBrandHeader: true,
        body: JSON.stringify({
          token: token.trim(),
          full_name: fullName.trim() || undefined,
        }),
      });
      setAcceptedPath(result.next_path);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Não foi possível validar o convite agora.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-[calc(100vh-3rem)] items-center justify-center px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-5 flex items-center gap-3">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-teal-700 text-white">
            <KeyRound className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">{SECURITY_COPY.inviteHeading}</h1>
            <p className="text-xs text-slate-500">Validação por link seguro de uso único</p>
          </div>
        </div>

        <p className="mb-5 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          {SECURITY_COPY.inviteNoPasswordNotice}
        </p>

        {errorMessage && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
          >
            {errorMessage}
          </div>
        )}

        {acceptedPath ? (
          <div className="space-y-4 text-center">
            <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600" aria-hidden="true" />
            <p className="text-sm font-medium text-slate-800">
              Convite validado com sucesso. Continue para finalizar a configuração do seu acesso.
            </p>
            <Link
              href={acceptedPath}
              className="inline-flex w-full items-center justify-center rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
            >
              Continuar
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="invite-name" className="text-sm font-medium text-slate-700">
                Nome completo
              </label>
              <input
                id="invite-name"
                name="fullName"
                type="text"
                autoComplete="name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm text-slate-900"
                placeholder="Seu nome"
              />
            </div>

            <button
              type="submit"
              disabled={submitting || !token}
              className="w-full rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:opacity-60"
            >
              {submitting ? "Confirmando convite..." : "Confirmar e ativar acesso"}
            </button>

            <div className="text-center">
              <Link
                href={MODULE_COPY.access.loginPath}
                className="text-sm text-slate-600 hover:text-slate-900"
              >
                Voltar para o login
              </Link>
            </div>
          </form>
        )}
      </div>
    </main>
  );
}
