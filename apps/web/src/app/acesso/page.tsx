"use client";

import {
  hasVerifiedTwoFactor,
  mapSessionPayload,
  MFA_ONBOARDING_PATH,
  MODULE_COPY,
  SECURITY_COPY,
} from "@gadap/shared";
import { Lock, Mail, ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/brand/api-client";
import { getSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase/client";

export default function AccessPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "reset">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [touchedEmail, setTouchedEmail] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const emailInvalid = touchedEmail && !email.includes("@");

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTouchedEmail(true);
    setErrorMessage(null);
    setInfoMessage(null);

    if (!email.includes("@") || !password) {
      setErrorMessage("Informe um e-mail válido e sua senha para continuar.");
      return;
    }

    const supabase = getSupabaseBrowserClient();
    if (!supabase) {
      setErrorMessage(
        "O serviço de autenticação ainda não foi configurado neste ambiente local.",
      );
      return;
    }

    setSubmitting(true);
    try {
      const { data, error } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (error || !data.session) {
        setErrorMessage("E-mail ou senha inválidos. Verifique os dados e tente novamente.");
        return;
      }

      const { data: assurance } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
      try {
        const rawSession = await apiFetch<Parameters<typeof mapSessionPayload>[0]>(
          "/api/v1/auth/me",
          {
            accessToken: data.session.access_token,
            skipBrandHeader: true,
          },
        );
        const session = mapSessionPayload(rawSession);
        if (
          session.requiresTwoFactorOnboarding ||
          (session.isPlatformAdmin && !hasVerifiedTwoFactor(assurance?.currentLevel))
        ) {
          router.replace(MFA_ONBOARDING_PATH);
          return;
        }
      } catch {
        if (
          assurance?.nextLevel &&
          hasVerifiedTwoFactor(assurance.nextLevel) &&
          !hasVerifiedTwoFactor(assurance.currentLevel)
        ) {
          router.replace(MFA_ONBOARDING_PATH);
          return;
        }
      }

      router.replace(MODULE_COPY.access.brandSelectPath);
      router.refresh();
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTouchedEmail(true);
    setErrorMessage(null);
    setInfoMessage(null);

    if (!email.includes("@")) {
      setErrorMessage("Informe um e-mail válido para receber o link de redefinição.");
      return;
    }

    setSubmitting(true);
    try {
      const response = await apiFetch<{ message: string }>(
        "/api/v1/auth/password-reset/request",
        {
          method: "POST",
          skipBrandHeader: true,
          body: JSON.stringify({ email: email.trim() }),
        },
      );
      setInfoMessage(response.message || SECURITY_COPY.passwordResetSuccess);
    } catch {
      setInfoMessage(SECURITY_COPY.passwordResetSuccess);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-[calc(100vh-3rem)] items-center justify-center px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6">
          <div className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-white">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            GADAP Studio
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {mode === "login"
              ? "Acesse sua operação editorial multi-marca com segurança."
              : SECURITY_COPY.passwordResetHeading}
          </p>
        </div>

        {!isSupabaseConfigured() && (
          <div
            role="note"
            className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
          >
            Ambiente local sem credenciais de autenticação configuradas. Preencha as variáveis
            públicas no arquivo de ambiente para conectar ao serviço real.
          </div>
        )}

        {errorMessage && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
          >
            {errorMessage}
          </div>
        )}

        {infoMessage && (
          <div
            role="status"
            className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
          >
            {infoMessage}
          </div>
        )}

        {mode === "login" ? (
          <form onSubmit={handleLogin} noValidate className="space-y-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-email" className="text-sm font-medium text-slate-700">
                E-mail corporativo
              </label>
              <div className="relative">
                <Mail
                  className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  id="login-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  onBlur={() => setTouchedEmail(true)}
                  aria-invalid={emailInvalid ? "true" : undefined}
                  aria-describedby={emailInvalid ? "login-email-error" : undefined}
                  className="w-full rounded-lg border border-slate-300 py-2.5 pr-3 pl-9 text-sm text-slate-900"
                  placeholder="voce@empresa.com.br"
                />
              </div>
              {emailInvalid && (
                <span id="login-email-error" className="text-xs text-red-700">
                  Informe um endereço de e-mail válido.
                </span>
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-password" className="text-sm font-medium text-slate-700">
                Senha
              </label>
              <div className="relative">
                <Lock
                  className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  id="login-password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 py-2.5 pr-3 pl-9 text-sm text-slate-900"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
            >
              {submitting ? "Validando acesso..." : "Entrar no estúdio"}
            </button>

            <div className="pt-2 text-center">
              <button
                type="button"
                onClick={() => {
                  setMode("reset");
                  setErrorMessage(null);
                  setInfoMessage(null);
                }}
                className="text-sm font-medium text-teal-700 hover:text-teal-800"
              >
                Esqueci meu acesso (receber link seguro)
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleReset} noValidate className="space-y-4">
            <p className="text-xs text-slate-600">{SECURITY_COPY.inviteNoPasswordNotice}</p>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="reset-email" className="text-sm font-medium text-slate-700">
                E-mail cadastrado
              </label>
              <input
                id="reset-email"
                name="email"
                type="email"
                autoComplete="email"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                onBlur={() => setTouchedEmail(true)}
                aria-invalid={emailInvalid ? "true" : undefined}
                className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm text-slate-900"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:opacity-60"
            >
              {submitting ? "Enviando..." : "Enviar link de uso único"}
            </button>

            <div className="pt-2 text-center">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setErrorMessage(null);
                  setInfoMessage(null);
                }}
                className="text-sm font-medium text-slate-600 hover:text-slate-900"
              >
                Voltar para o login
              </button>
            </div>
          </form>
        )}
      </div>
    </main>
  );
}
