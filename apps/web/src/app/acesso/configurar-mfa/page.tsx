"use client";

import { MODULE_COPY, SECURITY_COPY } from "@gadap/shared";
import { ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/brand/api-client";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

export default function ConfigureTwoFactorPage() {
  const router = useRouter();
  const [factorId, setFactorId] = useState<string | null>(null);
  const [qrCode, setQrCode] = useState<string | null>(null);
  const [manualSecret, setManualSecret] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    async function initEnroll() {
      const supabase = getSupabaseBrowserClient();
      if (!supabase) {
        if (active) {
          setLoading(false);
          setErrorMessage(
            "Configure as variáveis públicas de autenticação para habilitar o aplicativo autenticador.",
          );
        }
        return;
      }

      const { data: factors } = await supabase.auth.mfa.listFactors();
      const existingVerified = factors?.totp?.find((f) => f.status === "verified");
      if (existingVerified && active) {
        setFactorId(existingVerified.id);
        setLoading(false);
        return;
      }

      const { data, error } = await supabase.auth.mfa.enroll({
        factorType: "totp",
        friendlyName: "GADAP Studio Authenticator",
      });
      if (!active) {
        return;
      }
      if (error || !data) {
        setErrorMessage("Não foi possível iniciar o cadastro da verificação em duas etapas.");
      } else {
        setFactorId(data.id);
        setQrCode(data.totp.qr_code);
        setManualSecret(data.totp.secret);
      }
      setLoading(false);
    }

    void initEnroll();
    return () => {
      active = false;
    };
  }, []);

  async function handleVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);
    const cleanedCode = code.replace(/\D/g, "");
    if (cleanedCode.length !== 6) {
      setErrorMessage("Digite os 6 dígitos exibidos no seu aplicativo autenticador.");
      return;
    }

    const supabase = getSupabaseBrowserClient();
    if (!supabase || !factorId) {
      setErrorMessage("Cadastro de verificação ainda não está pronto.");
      return;
    }

    setSubmitting(true);
    try {
      const { data: challenge, error: challengeError } = await supabase.auth.mfa.challenge({
        factorId,
      });
      if (challengeError || !challenge) {
        setErrorMessage("Não foi possível validar o desafio agora. Tente novamente.");
        return;
      }

      const { error: verifyError } = await supabase.auth.mfa.verify({
        factorId,
        challengeId: challenge.id,
        code: cleanedCode,
      });
      if (verifyError) {
        setErrorMessage("Código inválido ou expirado. Confira o aplicativo autenticador.");
        return;
      }

      const { data: sessionData } = await supabase.auth.getSession();
      if (sessionData.session?.access_token) {
        try {
          await apiFetch("/api/v1/auth/mfa/enrolled", {
            method: "POST",
            accessToken: sessionData.session.access_token,
            skipBrandHeader: true,
          });
        } catch {
          // Non-blocking audit notification
        }
      }

      router.replace(MODULE_COPY.access.brandSelectPath);
      router.refresh();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-[calc(100vh-3rem)] items-center justify-center px-4 py-12">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-start gap-3">
          <div className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">{SECURITY_COPY.twoFactorTitle}</h1>
            <p className="mt-1 text-sm text-slate-600">{SECURITY_COPY.twoFactorSubtitle}</p>
          </div>
        </div>

        {errorMessage && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
          >
            {errorMessage}
          </div>
        )}

        {loading ? (
          <p className="py-8 text-center text-sm text-slate-500">
            Preparando código de configuração...
          </p>
        ) : (
          <form onSubmit={handleVerify} className="space-y-5">
            {qrCode && (
              <div className="flex flex-col items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
                {/* Supabase returns an inline SVG data URI for TOTP setup */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={qrCode}
                  alt="Código QR para configurar aplicativo autenticador"
                  className="h-44 w-44 rounded-lg bg-white p-2"
                />
                {manualSecret && (
                  <p className="text-center text-xs text-slate-600">
                    Chave manual:{" "}
                    <code className="rounded bg-white px-2 py-0.5 font-mono text-slate-900">
                      {manualSecret}
                    </code>
                  </p>
                )}
              </div>
            )}

            <div className="flex flex-col gap-1.5">
              <label htmlFor="totp-code" className="text-sm font-medium text-slate-700">
                Código de 6 dígitos
              </label>
              <input
                id="totp-code"
                name="code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                maxLength={6}
                required
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-center font-mono text-lg tracking-widest text-slate-900"
                placeholder="000000"
              />
            </div>

            <button
              type="submit"
              disabled={submitting || !factorId}
              className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
            >
              {submitting ? "Verificando código..." : "Ativar verificação e continuar"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
