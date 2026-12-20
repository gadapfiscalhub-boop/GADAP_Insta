import { ENV_BANNER_COPY, normalizeAppEnv } from "@gadap/shared";
import { ShieldAlert } from "lucide-react";

export function EnvironmentBanner() {
  const env = normalizeAppEnv(process.env.NEXT_PUBLIC_APP_ENV);
  if (env === "production") {
    return null;
  }

  const copy = ENV_BANNER_COPY[env];

  return (
    <div
      role="status"
      className="sticky top-0 z-50 flex items-center justify-center gap-2 border-b border-amber-300 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-950"
    >
      <ShieldAlert className="h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
      <span className="rounded bg-amber-200 px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-amber-950">
        {copy.badge}
      </span>
      <span>{copy.message}</span>
    </div>
  );
}
