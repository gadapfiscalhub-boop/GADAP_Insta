"use client";

import { COMMAND_PALETTE_COPY, filterCommandsForUser } from "@gadap/shared";
import { Search, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useBrandStore } from "@/lib/brand/brand-store";

interface CommandPaletteProps {
  isPlatformAdmin?: boolean;
  twoFactorActive?: boolean;
}

export function CommandPalette({
  isPlatformAdmin = false,
  twoFactorActive = false,
}: CommandPaletteProps) {
  const router = useRouter();
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    // Reset query on brand switch to avoid stale cross-brand search state
    setQuery("");
  }, [activeBrand?.id]);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const results = filterCommandsForUser({
    role: activeBrand?.role ?? null,
    isPlatformAdmin,
    twoFactorActive,
    query,
  });

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-100 md:inline-flex"
      >
        <Search className="h-3.5 w-3.5" aria-hidden="true" />
        <span>{COMMAND_PALETTE_COPY.triggerLabel}</span>
        <kbd className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
          {COMMAND_PALETTE_COPY.shortcutHint}
        </kbd>
      </button>

      {open && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={COMMAND_PALETTE_COPY.triggerLabel}
          className="fixed inset-0 z-50 flex items-start justify-center bg-slate-900/40 pt-24"
        >
          <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-4 shadow-2xl">
            <div className="flex items-center gap-2 border-b border-slate-200 pb-3">
              <Search className="h-4 w-4 text-slate-400" aria-hidden="true" />
              <input
                autoFocus
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={COMMAND_PALETTE_COPY.placeholder}
                className="w-full text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
              />
              <button
                type="button"
                aria-label={COMMAND_PALETTE_COPY.closeLabel}
                onClick={() => setOpen(false)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <ul className="mt-3 max-h-72 space-y-1 overflow-y-auto">
              {results.length === 0 ? (
                <li className="py-6 text-center text-xs text-slate-500">
                  {COMMAND_PALETTE_COPY.empty}
                </li>
              ) : (
                results.map((cmd) => (
                  <li key={cmd.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        setQuery("");
                        router.push(cmd.href);
                      }}
                      className="w-full rounded-lg px-3 py-2 text-left transition hover:bg-slate-100"
                    >
                      <p className="text-sm font-medium text-slate-900">{cmd.label}</p>
                      <p className="text-xs text-slate-500">{cmd.description}</p>
                    </button>
                  </li>
                ))
              )}
            </ul>
          </div>
        </div>
      )}
    </>
  );
}
