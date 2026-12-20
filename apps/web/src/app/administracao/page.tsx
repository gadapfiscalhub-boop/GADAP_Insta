"use client";

import {
  mapAuditActionLabel,
  mapAuditLogPayload,
  mapBrandPayload,
  mapEmailConfigPayload,
  mapEmailDomainPayload,
  mapEmailDriverLabel,
  mapEmailQueuePayload,
  mapEmailStatusLabel,
  mapEmailSuppressionPayload,
  mapEmailTemplatePayload,
  mapOrganizationPayload,
  mapSessionPayload,
  mapSuperAdminPayload,
  MFA_ONBOARDING_PATH,
  MODULE_COPY,
  SECURITY_COPY,
  type AuditLogRecord,
  type BrandSummary,
  type EmailDomainRecord,
  type EmailHubConfig,
  type EmailQueueRecord,
  type EmailSuppressionRecord,
  type EmailTemplateRecord,
  type OrganizationSummary,
  type SessionSnapshot,
  type SuperAdminSummary,
} from "@gadap/shared";
import { AlertTriangle, Building2, Mail, ShieldAlert, ShieldCheck, Users } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch, ApiRequestError } from "@/lib/brand/api-client";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

type AdminTab = "orgs" | "admins" | "killSwitch" | "email" | "audit";

export default function PlatformAdminPage() {
  const router = useRouter();
  const killDialogRef = useRef<HTMLDialogElement>(null);

  const [tab, setTab] = useState<AdminTab>("orgs");
  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [orgs, setOrgs] = useState<OrganizationSummary[]>([]);
  const [brands, setBrands] = useState<BrandSummary[]>([]);
  const [superAdmins, setSuperAdmins] = useState<SuperAdminSummary[]>([]);
  const [emailConfig, setEmailConfig] = useState<EmailHubConfig | null>(null);
  const [emailDomains, setEmailDomains] = useState<EmailDomainRecord[]>([]);
  const [emailTemplates, setEmailTemplates] = useState<EmailTemplateRecord[]>([]);
  const [emailSuppressions, setEmailSuppressions] = useState<EmailSuppressionRecord[]>([]);
  const [emailQueue, setEmailQueue] = useState<EmailQueueRecord[]>([]);
  const [auditEntries, setAuditEntries] = useState<AuditLogRecord[]>([]);

  // Forms state
  const [orgLegalName, setOrgLegalName] = useState("");
  const [orgCnpj, setOrgCnpj] = useState("");
  const [orgUf, setOrgUf] = useState("SP");
  const [brandOrgId, setBrandOrgId] = useState("");
  const [brandName, setBrandName] = useState("");
  const [brandSlug, setBrandSlug] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [killScope, setKillScope] = useState<"USER" | "BRAND" | "GLOBAL">("GLOBAL");
  const [killTargetId, setKillTargetId] = useState("");
  const [killReason, setKillReason] = useState("");
  const [testRecipient, setTestRecipient] = useState("");

  const loadAll = useCallback(
    async (token: string) => {
      try {
        const [
          rawOrgs,
          rawBrands,
          rawAdmins,
          rawEmailCfg,
          rawDomains,
          rawTemplates,
          rawSup,
          rawQueue,
          rawAudit,
        ] = await Promise.all([
          apiFetch<Parameters<typeof mapOrganizationPayload>[0][]>(
            "/api/v1/admin/organizations",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapBrandPayload>[0][]>("/api/v1/admin/brands", {
            accessToken: token,
            skipBrandHeader: true,
          }),
          apiFetch<Parameters<typeof mapSuperAdminPayload>[0][]>(
            "/api/v1/admin/super-admins",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapEmailConfigPayload>[0]>(
            "/api/v1/admin/email/config",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapEmailDomainPayload>[0][]>(
            "/api/v1/admin/email/domains",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapEmailTemplatePayload>[0][]>(
            "/api/v1/admin/email/templates",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapEmailSuppressionPayload>[0][]>(
            "/api/v1/admin/email/suppressions",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapEmailQueuePayload>[0][]>(
            "/api/v1/admin/email/queue",
            { accessToken: token, skipBrandHeader: true },
          ),
          apiFetch<Parameters<typeof mapAuditLogPayload>[0][]>(
            "/api/v1/admin/audit-logs?limit=50",
            { accessToken: token, skipBrandHeader: true },
          ),
        ]);

        const mappedOrgs = rawOrgs.map(mapOrganizationPayload);
        setOrgs(mappedOrgs);
        if (mappedOrgs[0] && !brandOrgId) {
          setBrandOrgId(mappedOrgs[0].id);
        }
        setBrands(rawBrands.map(mapBrandPayload));
        setSuperAdmins(rawAdmins.map(mapSuperAdminPayload));
        setEmailConfig(mapEmailConfigPayload(rawEmailCfg));
        setEmailDomains(rawDomains.map(mapEmailDomainPayload));
        setEmailTemplates(rawTemplates.map(mapEmailTemplatePayload));
        setEmailSuppressions(rawSup.map(mapEmailSuppressionPayload));
        setEmailQueue(rawQueue.map(mapEmailQueuePayload));
        setAuditEntries(rawAudit.map(mapAuditLogPayload));
      } catch (err) {
        if (err instanceof ApiRequestError && err.mfaSetupRequired) {
          router.replace(err.mfaSetupRequired);
          return;
        }
        setErrorMessage(
          err instanceof ApiRequestError
            ? err.message
            : "Não foi possível carregar o painel administrativo.",
        );
      }
    },
    [brandOrgId, router],
  );

  useEffect(() => {
    let active = true;
    async function init() {
      const supabase = getSupabaseBrowserClient();
      if (!supabase) {
        if (active) {
          setLoading(false);
        }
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
        if (!active) {
          return;
        }
        if (mapped.requiresTwoFactorOnboarding || !mapped.twoFactorActive) {
          router.replace(MFA_ONBOARDING_PATH);
          return;
        }
        if (!mapped.isPlatformAdmin) {
          router.replace(MODULE_COPY.access.brandSelectPath);
          return;
        }
        setSession(mapped);
        setAccessToken(token);
        await loadAll(token);
      } catch (err) {
        if (err instanceof ApiRequestError && err.mfaSetupRequired) {
          router.replace(err.mfaSetupRequired);
          return;
        }
        if (active) {
          setErrorMessage("Não foi possível validar suas permissões administrativas.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void init();
    return () => {
      active = false;
    };
  }, [loadAll, router]);

  async function handleCreateOrg(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/admin/organizations", {
        method: "POST",
        accessToken,
        skipBrandHeader: true,
        body: JSON.stringify({
          legal_name: orgLegalName.trim(),
          cnpj: orgCnpj.trim() || undefined,
          state_uf: orgUf.trim().toUpperCase() || undefined,
        }),
      });
      setOrgLegalName("");
      setOrgCnpj("");
      setFeedback("Empresa cadastrada com sucesso.");
      await loadAll(accessToken);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao cadastrar empresa.");
    }
  }

  async function handleCreateBrand(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/admin/brands", {
        method: "POST",
        accessToken,
        skipBrandHeader: true,
        body: JSON.stringify({
          organization_id: brandOrgId,
          display_name: brandName.trim(),
          slug: brandSlug.trim().toLowerCase(),
        }),
      });
      setBrandName("");
      setBrandSlug("");
      setFeedback("Marca criada com sucesso.");
      await loadAll(accessToken);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao criar marca.");
    }
  }

  async function handleInviteAdmin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/admin/super-admins", {
        method: "POST",
        accessToken,
        skipBrandHeader: true,
        body: JSON.stringify({ invite_email: inviteEmail.trim() }),
      });
      setInviteEmail("");
      setFeedback("Convite seguro enviado sem senha por e-mail.");
      await loadAll(accessToken);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Erro ao enviar convite.");
    }
  }

  function handleOpenKillSwitchDialog(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!killReason.trim()) {
      setErrorMessage("Informe o motivo do encerramento imediato de sessões.");
      return;
    }
    killDialogRef.current?.showModal();
  }

  async function handleConfirmKillSwitch() {
    killDialogRef.current?.close();
    if (!accessToken) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/admin/sessions/kill-switch", {
        method: "POST",
        accessToken,
        skipBrandHeader: true,
        body: JSON.stringify({
          scope: killScope,
          target_user_id: killScope === "USER" ? killTargetId.trim() : undefined,
          target_brand_profile_id: killScope === "BRAND" ? killTargetId.trim() : undefined,
          reason: killReason.trim(),
        }),
      });
      setKillReason("");
      setKillTargetId("");
      setFeedback("Sessões encerradas imediatamente e registradas no Histórico de Auditoria.");
      await loadAll(accessToken);
    } catch (err) {
      setErrorMessage(err instanceof ApiRequestError ? err.message : "Falha ao encerrar sessões.");
    }
  }

  async function handleSendTestEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) return;
    setErrorMessage(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/admin/email/test-send", {
        method: "POST",
        accessToken,
        skipBrandHeader: true,
        body: JSON.stringify({ recipient_email: testRecipient.trim() }),
      });
      setTestRecipient("");
      setFeedback("Disparo de teste processado pela Central de E-mail.");
      await loadAll(accessToken);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError ? err.message : "Erro ao processar disparo de teste.",
      );
    }
  }

  const tabs: { id: AdminTab; label: string; icon: typeof Building2 }[] = [
    { id: "orgs", label: "Empresas & Marcas", icon: Building2 },
    { id: "admins", label: "Administradores", icon: Users },
    { id: "killSwitch", label: "Encerrar Sessões", icon: ShieldAlert },
    { id: "email", label: "Central de E-mail", icon: Mail },
    { id: "audit", label: "Histórico de Auditoria", icon: ShieldCheck },
  ];

  return (
    <AppShell
      userId={session?.userId}
      userName={session?.fullName}
      isPlatformAdmin={session?.isPlatformAdmin ?? true}
      twoFactorActive={session?.twoFactorActive}
      accessToken={accessToken}
    >
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {MODULE_COPY.platformAdmin.title}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Gestão centralizada de empresas, administradores, sessões ativas, e-mails e auditoria.
        </p>
      </div>

      {feedback && (
        <div
          role="status"
          className="mb-5 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          {feedback}
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="mb-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {errorMessage}
        </div>
      )}

      <div
        role="tablist"
        aria-label="Seções da Administração da Plataforma"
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
        <p className="py-10 text-center text-sm text-slate-500">Carregando painel...</p>
      ) : (
        <>
          {tab === "orgs" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 bg-white p-6">
                <h2 className="text-base font-semibold text-slate-900">Cadastrar empresa</h2>
                <form onSubmit={handleCreateOrg} className="mt-4 space-y-3">
                  <div className="flex flex-col gap-1">
                    <label htmlFor="org-name" className="text-xs font-medium text-slate-700">
                      Razão social
                    </label>
                    <input
                      id="org-name"
                      type="text"
                      required
                      value={orgLegalName}
                      onChange={(e) => setOrgLegalName(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-3">
                    <div className="col-span-2 flex flex-col gap-1">
                      <label htmlFor="org-cnpj" className="text-xs font-medium text-slate-700">
                        CNPJ (alfanumérico, 14 caracteres)
                      </label>
                      <input
                        id="org-cnpj"
                        type="text"
                        maxLength={14}
                        value={orgCnpj}
                        onChange={(e) => setOrgCnpj(e.target.value)}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
                      />
                    </div>
                    <div className="flex flex-col gap-1">
                      <label htmlFor="org-uf" className="text-xs font-medium text-slate-700">
                        UF
                      </label>
                      <input
                        id="org-uf"
                        type="text"
                        maxLength={2}
                        value={orgUf}
                        onChange={(e) => setOrgUf(e.target.value)}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
                      />
                    </div>
                  </div>
                  <button
                    type="submit"
                    className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                  >
                    Salvar empresa
                  </button>
                </form>

                <ul className="mt-6 divide-y divide-slate-100 text-sm">
                  {orgs.map((org) => (
                    <li key={org.id} className="flex items-center justify-between py-2.5">
                      <div>
                        <p className="font-medium text-slate-900">{org.legalName}</p>
                        <p className="text-xs text-slate-500">
                          {org.cnpj || "Sem CNPJ"} • {org.stateUf || "—"}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>

              <section className="rounded-2xl border border-slate-200 bg-white p-6">
                <h2 className="text-base font-semibold text-slate-900">Criar marca</h2>
                <form onSubmit={handleCreateBrand} className="mt-4 space-y-3">
                  <div className="flex flex-col gap-1">
                    <label htmlFor="brand-org" className="text-xs font-medium text-slate-700">
                      Empresa vinculada
                    </label>
                    <select
                      id="brand-org"
                      required
                      value={brandOrgId}
                      onChange={(e) => setBrandOrgId(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    >
                      {orgs.map((org) => (
                        <option key={org.id} value={org.id}>
                          {org.legalName}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor="brand-name" className="text-xs font-medium text-slate-700">
                      Nome de exibição
                    </label>
                    <input
                      id="brand-name"
                      type="text"
                      required
                      value={brandName}
                      onChange={(e) => setBrandName(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label htmlFor="brand-slug" className="text-xs font-medium text-slate-700">
                      Identificador curto (letras minúsculas e hífens)
                    </label>
                    <input
                      id="brand-slug"
                      type="text"
                      required
                      value={brandSlug}
                      onChange={(e) => setBrandSlug(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
                  >
                    Criar marca
                  </button>
                </form>

                <ul className="mt-6 divide-y divide-slate-100 text-sm">
                  {brands.map((brand) => (
                    <li key={brand.id} className="flex items-center justify-between py-2.5">
                      <div>
                        <p className="font-medium text-slate-900">{brand.displayName}</p>
                        <p className="text-xs text-slate-500">
                          {brand.slug} • {brand.timezone}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          )}

          {tab === "admins" && (
            <section className="rounded-2xl border border-slate-200 bg-white p-6">
              <h2 className="text-base font-semibold text-slate-900">
                Administradores da Plataforma
              </h2>
              <form
                onSubmit={handleInviteAdmin}
                className="mt-4 flex flex-wrap items-end gap-3"
              >
                <div className="flex min-w-64 flex-1 flex-col gap-1">
                  <label htmlFor="invite-admin-email" className="text-xs font-medium text-slate-700">
                    Convidar por e-mail (link seguro, sem senha)
                  </label>
                  <input
                    id="invite-admin-email"
                    type="email"
                    autoComplete="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                >
                  Enviar convite
                </button>
              </form>

              <ul className="mt-6 divide-y divide-slate-100 text-sm">
                {superAdmins.map((admin) => (
                  <li key={admin.id} className="flex items-center justify-between py-3">
                    <div>
                      <p className="font-medium text-slate-900">{admin.fullName}</p>
                      <p className="text-xs text-slate-500">{admin.email}</p>
                    </div>
                    <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                      {admin.twoFactorEnrolledAt
                        ? SECURITY_COPY.twoFactorActiveBadge
                        : "Verificação pendente"}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {tab === "killSwitch" && (
            <section className="max-w-xl rounded-2xl border border-red-200 bg-white p-6">
              <div className="mb-4 flex items-center gap-2 text-red-700">
                <AlertTriangle className="h-5 w-5" aria-hidden="true" />
                <h2 className="text-base font-semibold">{SECURITY_COPY.killSwitchTitle}</h2>
              </div>
              <p className="mb-5 text-sm text-slate-600">{SECURITY_COPY.killSwitchWarning}</p>

              <form onSubmit={handleOpenKillSwitchDialog} className="space-y-4">
                <div className="flex flex-col gap-1">
                  <label htmlFor="kill-scope" className="text-xs font-medium text-slate-700">
                    Escopo
                  </label>
                  <select
                    id="kill-scope"
                    value={killScope}
                    onChange={(e) =>
                      setKillScope(e.target.value as "USER" | "BRAND" | "GLOBAL")
                    }
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="GLOBAL">Toda a plataforma</option>
                    <option value="BRAND">Marca específica</option>
                    <option value="USER">Usuário específico</option>
                  </select>
                </div>

                {killScope !== "GLOBAL" && (
                  <div className="flex flex-col gap-1">
                    <label htmlFor="kill-target" className="text-xs font-medium text-slate-700">
                      Identificador do alvo
                    </label>
                    <input
                      id="kill-target"
                      type="text"
                      required
                      value={killTargetId}
                      onChange={(e) => setKillTargetId(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                )}

                <div className="flex flex-col gap-1">
                  <label htmlFor="kill-reason" className="text-xs font-medium text-slate-700">
                    Motivo (registrado no Histórico de Auditoria)
                  </label>
                  <input
                    id="kill-reason"
                    type="text"
                    required
                    value={killReason}
                    onChange={(e) => setKillReason(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <button
                  type="submit"
                  className="rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800"
                >
                  Encerrar sessões agora
                </button>
              </form>
            </section>
          )}

          {tab === "email" && (
            <div className="space-y-6">
              {emailConfig && (
                <section className="rounded-2xl border border-slate-200 bg-white p-6">
                  <h2 className="text-base font-semibold text-slate-900">Provedor de envio</h2>
                  <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
                    <div>
                      <dt className="text-xs text-slate-500">Transporte ativo</dt>
                      <dd className="font-medium text-slate-900">
                        {mapEmailDriverLabel(emailConfig.driver)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-500">Remetente</dt>
                      <dd className="font-medium text-slate-900">{emailConfig.fromAddress}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-500">Redirecionamento de testes</dt>
                      <dd className="font-medium text-slate-900">
                        {emailConfig.stagingRedirectActive
                          ? `Ativo → ${emailConfig.stagingRedirectTarget || "não configurado"}`
                          : "Desativado (produção)"}
                      </dd>
                    </div>
                  </dl>

                  <form
                    onSubmit={handleSendTestEmail}
                    className="mt-6 flex flex-wrap items-end gap-3 border-t border-slate-100 pt-5"
                  >
                    <div className="flex min-w-64 flex-1 flex-col gap-1">
                      <label htmlFor="email-test-dest" className="text-xs font-medium text-slate-700">
                        Disparo de teste (destinatário)
                      </label>
                      <input
                        id="email-test-dest"
                        type="email"
                        required
                        value={testRecipient}
                        onChange={(e) => setTestRecipient(e.target.value)}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <button
                      type="submit"
                      className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                    >
                      Enviar teste
                    </button>
                  </form>
                </section>
              )}

              <div className="grid gap-6 lg:grid-cols-2">
                <section className="rounded-2xl border border-slate-200 bg-white p-6">
                  <h2 className="text-base font-semibold text-slate-900">
                    Domínios ({emailDomains.length}) & Modelos ({emailTemplates.length})
                  </h2>
                  <ul className="mt-4 divide-y divide-slate-100 text-sm">
                    {emailTemplates.map((tpl) => (
                      <li key={tpl.id} className="flex items-center justify-between py-2">
                        <span className="font-medium text-slate-800">{tpl.subjectTemplate}</span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                          {tpl.audienceLabel}
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>

                <section className="rounded-2xl border border-slate-200 bg-white p-6">
                  <h2 className="text-base font-semibold text-slate-900">
                    Fila recente ({emailQueue.length}) • Supressões ({emailSuppressions.length})
                  </h2>
                  <ul className="mt-4 divide-y divide-slate-100 text-sm">
                    {emailQueue.slice(0, 8).map((item) => (
                      <li key={item.id} className="flex items-center justify-between py-2">
                        <div>
                          <p className="font-medium text-slate-800">{item.intendedRecipient}</p>
                          {item.redirectedToStaging && (
                            <p className="text-xs text-amber-700">
                              Entregue em {item.actualRecipient}
                            </p>
                          )}
                        </div>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                          {mapEmailStatusLabel(item.status)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>
            </div>
          )}

          {tab === "audit" && (
            <section className="overflow-x-auto rounded-2xl border border-slate-200 bg-white p-6">
              <h2 className="mb-4 text-base font-semibold text-slate-900">
                Histórico de Auditoria
              </h2>
              <table className="w-full min-w-[640px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Data / Hora</th>
                    <th className="py-2 pr-4">Evento</th>
                    <th className="py-2 pr-4">Recurso</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditEntries.map((entry) => (
                    <tr key={entry.id}>
                      <td className="py-2.5 pr-4 text-xs text-slate-500">
                        {new Date(entry.createdAt).toLocaleString("pt-BR")}
                      </td>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">
                        {mapAuditActionLabel(entry.action)}
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-slate-600">{entry.resourceType}</td>
                      <td className="py-2.5 text-xs text-slate-600">
                        {entry.httpStatus ?? "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </>
      )}

      {/* Native modal confirmation dialog for Kill Switch */}
      <dialog
        ref={killDialogRef}
        aria-labelledby="kill-dialog-title"
        className="m-auto w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl"
      >
        <h2 id="kill-dialog-title" className="text-lg font-bold text-slate-900">
          {SECURITY_COPY.killSwitchConfirmLabel}
        </h2>
        <p className="mt-2 text-sm text-slate-600">{SECURITY_COPY.killSwitchWarning}</p>
        <div className="mt-6 flex justify-end gap-3">
          <button
            type="button"
            autoFocus
            onClick={() => killDialogRef.current?.close()}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleConfirmKillSwitch}
            className="rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800"
          >
            Encerrar agora
          </button>
        </div>
      </dialog>
    </AppShell>
  );
}
