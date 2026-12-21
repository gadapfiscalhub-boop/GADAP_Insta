"use client";

import {
  CLIENT_PORTAL_COPY,
  formatBrlFromCents,
  mapBillingStatusLabel,
  type ClientPortalPeriodRecord,
  type NotificationItemRecord,
} from "@gadap/shared";
import { FileCheck2, Megaphone, Receipt } from "lucide-react";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useBrandStore } from "@/lib/brand/brand-store";

export default function PortalClientePage() {
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const [statements] = useState<ClientPortalPeriodRecord[]>([]);
  const [notices] = useState<NotificationItemRecord[]>([]);

  return (
    <AppShell>
      <div className="space-y-8">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{CLIENT_PORTAL_COPY.pageTitle}</h1>
          <p className="mt-1 text-sm text-slate-600">{CLIENT_PORTAL_COPY.pageSubtitle}</p>
          <p className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
            Marca ativa: {activeBrand?.displayName ?? "Nenhuma selecionada"}
          </p>
        </div>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Receipt className="h-5 w-5 text-teal-700" aria-hidden="true" />
            {CLIENT_PORTAL_COPY.statementsTitle}
          </h2>
          {statements.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600">{CLIENT_PORTAL_COPY.emptyStatements}</p>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100 text-sm">
              {statements.map((stmt) => (
                <li key={stmt.id} className="flex items-center justify-between py-3">
                  <div>
                    <p className="font-medium text-slate-900">{stmt.billing_month}</p>
                    <p className="text-xs text-slate-500">{mapBillingStatusLabel(stmt.status)}</p>
                  </div>
                  <p className="font-semibold text-slate-900">
                    {formatBrlFromCents(stmt.total_client_price_cents)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <FileCheck2 className="h-5 w-5 text-slate-700" aria-hidden="true" />
            {CLIENT_PORTAL_COPY.contentTitle}
          </h2>
          <p className="mt-3 text-sm text-slate-600">{CLIENT_PORTAL_COPY.emptyContent}</p>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Megaphone className="h-5 w-5 text-amber-600" aria-hidden="true" />
            {CLIENT_PORTAL_COPY.noticesTitle}
          </h2>
          {notices.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600">{CLIENT_PORTAL_COPY.emptyNotices}</p>
          ) : (
            <ul className="mt-4 space-y-2 text-sm">
              {notices.map((notice) => (
                <li key={notice.id} className="rounded-lg bg-slate-50 p-3">
                  <p className="font-medium text-slate-900">{notice.title}</p>
                  <p className="mt-0.5 text-xs text-slate-600">{notice.body}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </AppShell>
  );
}
