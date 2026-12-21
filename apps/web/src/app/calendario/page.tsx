"use client";

import {
  CALENDAR_COPY,
  mapHealthSeverityLabel,
  mapScheduleStatusLabel,
  type HealthAlertRecord,
  type ScheduleRecord,
} from "@gadap/shared";
import { AlertTriangle, Calendar, Clock, PackageCheck, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useBrandStore } from "@/lib/brand/brand-store";

export default function CalendarioPage() {
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const [schedules] = useState<ScheduleRecord[]>([]);
  const [alerts] = useState<HealthAlertRecord[]>([]);
  const [selectedLocalDateTime, setSelectedLocalDateTime] = useState("");
  const [ackQuietHours, setAckQuietHours] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedHour = selectedLocalDateTime
    ? new Date(selectedLocalDateTime).getHours()
    : null;
  const inQuietHours =
    selectedHour !== null && !Number.isNaN(selectedHour)
      ? selectedHour >= 22 || selectedHour < 7
      : false;

  function handlePreviewSchedule(e: React.FormEvent) {
    e.preventDefault();
    if (!activeBrand?.id || !selectedLocalDateTime) return;
    if (inQuietHours && !ackQuietHours) {
      setNotice(CALENDAR_COPY.quietHoursLabel);
      return;
    }
    const utcIso = new Date(selectedLocalDateTime).toISOString();
    setNotice(`Horário pronto para envio (referência internacional: ${utcIso}).`);
  }

  return (
    <AppShell>
      <div className="space-y-8">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{CALENDAR_COPY.pageTitle}</h1>
          <p className="mt-1 text-sm text-slate-600">{CALENDAR_COPY.pageSubtitle}</p>
          <p className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
            <Clock className="h-3.5 w-3.5" aria-hidden="true" />
            Marca ativa: {activeBrand?.displayName ?? "Nenhuma selecionada"} · Fuso:{" "}
            {activeBrand?.timezone ?? "America/Sao_Paulo"}
          </p>
        </div>

        <section
          aria-labelledby="health-alerts-heading"
          className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <h2
            id="health-alerts-heading"
            className="flex items-center gap-2 text-base font-semibold text-slate-900"
          >
            <ShieldAlert className="h-5 w-5 text-amber-600" aria-hidden="true" />
            {CALENDAR_COPY.healthAlertsTitle}
          </h2>
          {alerts.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600">{CALENDAR_COPY.healthAlertsEmpty}</p>
          ) : (
            <ul className="mt-4 space-y-2">
              {alerts.map((alert) => (
                <li
                  key={alert.code}
                  className="flex items-start justify-between gap-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm"
                >
                  <div>
                    <p className="font-semibold text-amber-950">{alert.title}</p>
                    <p className="text-amber-900">{alert.message}</p>
                  </div>
                  <span className="shrink-0 rounded-full bg-amber-200 px-2.5 py-0.5 text-xs font-medium text-amber-950">
                    {mapHealthSeverityLabel(alert.severity)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Calendar className="h-5 w-5 text-slate-700" aria-hidden="true" />
            {CALENDAR_COPY.scheduleFormTitle}
          </h2>
          <p className="mt-1 text-xs text-slate-500">{CALENDAR_COPY.feedIntervalHint}</p>

          <form onSubmit={handlePreviewSchedule} className="mt-4 space-y-4">
            <div>
              <label
                htmlFor="schedule-datetime"
                className="block text-sm font-medium text-slate-700"
              >
                Data e hora local da marca
              </label>
              <input
                id="schedule-datetime"
                type="datetime-local"
                value={selectedLocalDateTime}
                onChange={(e) => setSelectedLocalDateTime(e.target.value)}
                className="mt-1 block w-full max-w-sm rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none"
              />
            </div>

            {inQuietHours && (
              <label className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
                <span className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={ackQuietHours}
                    onChange={(e) => setAckQuietHours(e.target.checked)}
                    className="rounded border-amber-400"
                  />
                  {CALENDAR_COPY.quietHoursLabel}
                </span>
              </label>
            )}

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={!activeBrand?.id || !selectedLocalDateTime}
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Validar agendamento
              </button>
              <span className="text-xs text-slate-500">{CALENDAR_COPY.nonProdBlockNotice}</span>
            </div>

            {notice && (
              <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
                {notice}
              </p>
            )}
          </form>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <PackageCheck className="h-5 w-5 text-teal-700" aria-hidden="true" />
            Programação da Marca
          </h2>
          {schedules.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600">
              Nenhum agendamento registrado para a marca ativa.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="py-2 pr-4">Conteúdo</th>
                    <th className="py-2 pr-4">Horário Local</th>
                    <th className="py-2 pr-4">Referência Internacional</th>
                    <th className="py-2 pr-4">Situação</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {schedules.map((item) => (
                    <tr key={item.id}>
                      <td className="py-3 pr-4 font-medium text-slate-900">
                        {item.content_title}
                        {item.day_rollover && (
                          <p className="text-xs text-amber-700">{CALENDAR_COPY.dayRolloverNotice}</p>
                        )}
                      </td>
                      <td className="py-3 pr-4 text-slate-700">{item.local_iso}</td>
                      <td className="py-3 pr-4 text-slate-500">{item.scheduled_at_utc}</td>
                      <td className="py-3 pr-4">
                        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-800">
                          {mapScheduleStatusLabel(item.status)}
                        </span>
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
