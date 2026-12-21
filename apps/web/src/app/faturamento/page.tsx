"use client";

import {
  BILLING_COPY,
  formatBrlFromCents,
  mapBillingStatusLabel,
  type BillingPeriodRecord,
} from "@gadap/shared";
import { Calculator, Lock, Receipt } from "lucide-react";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useBrandStore } from "@/lib/brand/brand-store";

export default function FaturamentoPage() {
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const [selectedMonth, setSelectedMonth] = useState("2026-12");
  const [periods] = useState<BillingPeriodRecord[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  function handlePrepareEstimate() {
    if (!activeBrand?.id) return;
    setNotice(
      `Competência ${selectedMonth}-01 preparada no fuso ${activeBrand.timezone}.`,
    );
  }

  return (
    <AppShell>
      <div className="space-y-8">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{BILLING_COPY.pageTitle}</h1>
          <p className="mt-1 text-sm text-slate-600">{BILLING_COPY.pageSubtitle}</p>
          <p className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            {BILLING_COPY.frozenNotice}
          </p>
        </div>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Calculator className="h-5 w-5 text-slate-700" aria-hidden="true" />
            {BILLING_COPY.estimateActionLabel}
          </h2>
          <p className="mt-1 text-xs text-slate-500">{BILLING_COPY.timezoneCutoffNotice}</p>

          <div className="mt-4 flex flex-wrap items-end gap-4">
            <div>
              <label htmlFor="billing-month" className="block text-sm font-medium text-slate-700">
                Mês de competência
              </label>
              <input
                id="billing-month"
                type="month"
                value={selectedMonth}
                onChange={(e) => setSelectedMonth(e.target.value)}
                className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
            </div>

            <button
              type="button"
              disabled={!activeBrand?.id}
              onClick={handlePrepareEstimate}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {BILLING_COPY.estimateActionLabel}
            </button>
          </div>

          {notice && (
            <p className="mt-4 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
              {notice}
            </p>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Receipt className="h-5 w-5 text-teal-700" aria-hidden="true" />
            Períodos da Marca
          </h2>

          {periods.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600">{BILLING_COPY.emptyPeriods}</p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="py-2 pr-4">Competência</th>
                    <th className="py-2 pr-4">Situação</th>
                    <th className="py-2 pr-4">{BILLING_COPY.clientPriceLabel}</th>
                    <th className="py-2 pr-4">{BILLING_COPY.internalCostLabel}</th>
                    <th className="py-2 pr-4">{BILLING_COPY.tokenCostLabel}</th>
                    <th className="py-2 pr-4">{BILLING_COPY.marginLabel}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {periods.map((period) => (
                    <tr key={period.id}>
                      <td className="py-3 pr-4 font-medium text-slate-900">
                        {period.billing_month}
                      </td>
                      <td className="py-3 pr-4">
                        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-800">
                          {mapBillingStatusLabel(period.status)}
                        </span>
                      </td>
                      <td className="py-3 pr-4 font-medium text-slate-900">
                        {formatBrlFromCents(period.total_client_price_cents)}
                      </td>
                      <td className="py-3 pr-4 text-slate-700">
                        {formatBrlFromCents(period.total_internal_cost_cents)}
                      </td>
                      <td className="py-3 pr-4 text-slate-700">
                        {formatBrlFromCents(period.total_token_cost_cents)}
                      </td>
                      <td className="py-3 pr-4 font-medium text-emerald-700">
                        {formatBrlFromCents(period.total_margin_cents)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
