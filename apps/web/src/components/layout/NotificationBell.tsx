"use client";

import {
  mapNotificationCategoryLabel,
  NOTIFICATIONS_COPY,
  type NotificationCategoryWire,
  type NotificationItemRecord,
} from "@gadap/shared";
import { Bell, Check } from "lucide-react";
import { useEffect, useState } from "react";
import { useBrandStore } from "@/lib/brand/brand-store";

interface NotificationBellProps {
  accessToken?: string | null;
}

const CATEGORIES: Array<"ALL" | NotificationCategoryWire> = [
  "ALL",
  "CRITICAL",
  "APPROVALS",
  "BILLING",
  "SERIES",
  "SYSTEM",
];

export function NotificationBell({ accessToken = null }: NotificationBellProps) {
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<"ALL" | NotificationCategoryWire>("ALL");
  const [items, setItems] = useState<NotificationItemRecord[]>([]);

  useEffect(() => {
    // Clean brand switch reset: clear previous brand notices immediately
    setItems([]);
    setCategory("ALL");
    if (!activeBrand?.id || !accessToken) return;
    const controller = new AbortController();
    const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
    fetch(`${baseUrl}/api/v1/workspace/notifications`, {
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "X-Brand-Profile-Id": activeBrand.id,
      },
      cache: "no-store",
      signal: controller.signal,
    })
      .then((res) => (res.ok ? res.json() : []))
      .then((data: NotificationItemRecord[]) => setItems(Array.isArray(data) ? data : []))
      .catch(() => {
        // Silent fallback when API is offline during static preview
      });
    return () => controller.abort();
  }, [activeBrand?.id, accessToken]);

  const filtered =
    category === "ALL" ? items : items.filter((item) => item.category === category);
  const unreadCount = items.filter((item) => !item.read_at).length;

  function markRead(id: string) {
    setItems((prev) =>
      prev.map((item) =>
        item.id === id ? { ...item, read_at: new Date().toISOString() } : item,
      ),
    );
    if (!activeBrand?.id || !accessToken) return;
    const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
    void fetch(`${baseUrl}/api/v1/workspace/notifications/${id}/read`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        "X-Brand-Profile-Id": activeBrand.id,
      },
    });
  }

  return (
    <div className="relative">
      <button
        type="button"
        aria-label={NOTIFICATIONS_COPY.title}
        onClick={() => setOpen((v) => !v)}
        className="relative inline-flex items-center rounded-lg border border-slate-300 bg-white p-2 text-slate-700 transition hover:bg-slate-100"
      >
        <Bell className="h-4 w-4" aria-hidden="true" />
        {unreadCount > 0 && (
          <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
            {unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-40 mt-2 w-96 rounded-xl border border-slate-200 bg-white p-4 shadow-lg">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">{NOTIFICATIONS_COPY.title}</h3>
            <span className="text-xs text-slate-500">
              {activeBrand?.displayName ?? "Sem marca ativa"}
            </span>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setCategory(cat)}
                className={`rounded-full px-2.5 py-1 text-xs font-medium transition ${
                  category === cat
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {cat === "ALL"
                  ? NOTIFICATIONS_COPY.allCategoriesLabel
                  : mapNotificationCategoryLabel(cat)}
              </button>
            ))}
          </div>

          <div className="mt-3 max-h-72 space-y-2 overflow-y-auto">
            {filtered.length === 0 ? (
              <p className="py-4 text-center text-xs text-slate-500">
                {NOTIFICATIONS_COPY.empty}
              </p>
            ) : (
              filtered.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-lg border p-3 text-xs ${
                    item.read_at
                      ? "border-slate-100 bg-slate-50 text-slate-600"
                      : "border-slate-200 bg-white text-slate-900"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold">{item.title}</p>
                    <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                      {mapNotificationCategoryLabel(item.category)}
                    </span>
                  </div>
                  <p className="mt-1">{item.body}</p>
                  {!item.read_at && (
                    <button
                      type="button"
                      onClick={() => markRead(item.id)}
                      className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-teal-700 hover:underline"
                    >
                      <Check className="h-3 w-3" aria-hidden="true" />
                      {NOTIFICATIONS_COPY.markReadLabel}
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
