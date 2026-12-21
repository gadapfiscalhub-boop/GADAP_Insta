"use client";

import { MODULE_COPY, ROLE_COPY, SECURITY_COPY } from "@gadap/shared";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut, ShieldCheck, Settings } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { BrandSwitcher } from "@/components/layout/BrandSwitcher";
import { CommandPalette } from "@/components/layout/CommandPalette";
import { ContextualHelpDrawer } from "@/components/layout/ContextualHelpDrawer";
import { NotificationBell } from "@/components/layout/NotificationBell";
import { performCleanLogout } from "@/lib/brand/switch-brand";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

interface AppShellProps {
  children: ReactNode;
  userId?: string | null;
  userName?: string | null;
  isPlatformAdmin?: boolean;
  twoFactorActive?: boolean;
  accessToken?: string | null;
}

export function AppShell({
  children,
  userId = null,
  userName = null,
  isPlatformAdmin = false,
  twoFactorActive = false,
  accessToken = null,
}: AppShellProps) {
  const router = useRouter();
  const queryClient = useQueryClient();

  async function handleLogout() {
    const supabase = getSupabaseBrowserClient();
    if (supabase) {
      await supabase.auth.signOut();
    }
    await performCleanLogout({ userId, queryClient, router });
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-6">
            <Link
              href={MODULE_COPY.access.brandSelectPath}
              className="text-lg font-bold tracking-tight text-slate-900"
            >
              GADAP Studio
            </Link>
            <nav aria-label="Navegação principal" className="flex items-center gap-4 text-sm">
              <Link
                href={MODULE_COPY.access.brandSelectPath}
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                Marcas
              </Link>
              <Link
                href={MODULE_COPY.studio.path}
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                Estúdio
              </Link>
              <Link
                href={MODULE_COPY.series.path}
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                Séries
              </Link>
              <Link
                href={MODULE_COPY.calendar.path}
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                Calendário
              </Link>
              <Link
                href={MODULE_COPY.clientsBrands.path}
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                {MODULE_COPY.clientsBrands.title}
              </Link>
              <Link
                href={MODULE_COPY.billing.path}
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                Faturamento
              </Link>
              <Link
                href="/portal"
                className="font-medium text-slate-600 hover:text-slate-900"
              >
                Portal
              </Link>
              {isPlatformAdmin && (
                <Link
                  href={MODULE_COPY.platformAdmin.path}
                  className="inline-flex items-center gap-1.5 font-medium text-slate-600 hover:text-slate-900"
                >
                  <Settings className="h-4 w-4" aria-hidden="true" />
                  {MODULE_COPY.platformAdmin.title}
                </Link>
              )}
            </nav>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <CommandPalette
              isPlatformAdmin={isPlatformAdmin}
              twoFactorActive={twoFactorActive}
            />
            <BrandSwitcher accessToken={accessToken} />
            <NotificationBell accessToken={accessToken} />
            <ContextualHelpDrawer />
            {twoFactorActive && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 ring-1 ring-emerald-200">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                {SECURITY_COPY.twoFactorActiveBadge}
              </span>
            )}
            {userName && (
              <div className="hidden text-right text-xs sm:block">
                <p className="font-semibold text-slate-900">{userName}</p>
                {isPlatformAdmin && (
                  <p className="text-slate-500">{ROLE_COPY.platformAdmin}</p>
                )}
              </div>
            )}
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              Sair
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-8">{children}</main>
    </div>
  );
}
