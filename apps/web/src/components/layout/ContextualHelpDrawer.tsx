"use client";

import { getContextualHelpForPath, HELP_COPY } from "@gadap/shared";
import { HelpCircle, X } from "lucide-react";
import { usePathname } from "next/navigation";
import { useState } from "react";

interface ContextualHelpDrawerProps {
  isClientView?: boolean;
}

export function ContextualHelpDrawer({ isClientView = false }: ContextualHelpDrawerProps) {
  const pathname = usePathname() ?? "/";
  const [open, setOpen] = useState(false);
  const [tourIndex, setTourIndex] = useState(0);

  const topic = getContextualHelpForPath(pathname, isClientView);

  return (
    <>
      <button
        type="button"
        aria-label={HELP_COPY.triggerLabel}
        onClick={() => {
          setTourIndex(0);
          setOpen(true);
        }}
        className="inline-flex items-center rounded-lg border border-slate-300 bg-white p-2 text-slate-700 transition hover:bg-slate-100"
      >
        <HelpCircle className="h-4 w-4" aria-hidden="true" />
      </button>

      {open && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={HELP_COPY.drawerTitle}
          className="fixed inset-0 z-50 flex justify-end bg-slate-900/30"
        >
          <div className="flex h-full w-full max-w-md flex-col bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-4">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  {HELP_COPY.drawerTitle}
                </p>
                <h2 className="text-lg font-bold text-slate-900">{topic.title}</h2>
              </div>
              <button
                type="button"
                aria-label="Fechar"
                onClick={() => setOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div className="mt-4 flex-1 space-y-6 overflow-y-auto text-sm">
              <p className="text-slate-600">{topic.summary}</p>

              <section>
                <h3 className="font-semibold text-slate-900">{HELP_COPY.checklistTitle}</h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-700">
                  {topic.checklist.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </section>

              <section>
                <h3 className="font-semibold text-slate-900">{HELP_COPY.glossaryTitle}</h3>
                <dl className="mt-2 space-y-2">
                  {topic.glossary.map((entry) => (
                    <div key={entry.term} className="rounded-lg bg-slate-50 p-3">
                      <dt className="font-medium text-slate-900">{entry.term}</dt>
                      <dd className="mt-0.5 text-xs text-slate-600">{entry.meaning}</dd>
                    </div>
                  ))}
                </dl>
              </section>

              <section className="rounded-lg border border-teal-200 bg-teal-50 p-4">
                <h3 className="font-semibold text-teal-950">{HELP_COPY.tourTitle}</h3>
                <p className="mt-2 text-xs text-teal-900">{topic.tourSteps[tourIndex]}</p>
                <div className="mt-3 flex items-center justify-between">
                  <button
                    type="button"
                    disabled={tourIndex === 0}
                    onClick={() => setTourIndex((i) => Math.max(0, i - 1))}
                    className="text-xs font-medium text-teal-800 disabled:opacity-40"
                  >
                    {HELP_COPY.tourPrevLabel}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (tourIndex < topic.tourSteps.length - 1) {
                        setTourIndex((i) => i + 1);
                      } else {
                        setOpen(false);
                      }
                    }}
                    className="rounded-md bg-teal-800 px-3 py-1 text-xs font-medium text-white hover:bg-teal-900"
                  >
                    {tourIndex < topic.tourSteps.length - 1
                      ? HELP_COPY.tourNextLabel
                      : HELP_COPY.tourDoneLabel}
                  </button>
                </div>
              </section>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
