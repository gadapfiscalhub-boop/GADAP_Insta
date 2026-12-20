import { BRAND_PROFILE_HEADER } from "@gadap/shared";
import { useBrandStore } from "./brand-store";
import { getBrandRequestSignal } from "./request-controller";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export interface ApiFetchOptions extends Omit<RequestInit, "signal"> {
  accessToken?: string | null;
  brandIdOverride?: string | null;
  skipBrandHeader?: boolean;
}

export class ApiRequestError extends Error {
  status: number;
  mfaSetupRequired: string | null;

  constructor(message: string, status: number, mfaSetupRequired: string | null = null) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.mfaSetupRequired = mfaSetupRequired;
  }
}

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {},
): Promise<T> {
  const { accessToken, brandIdOverride, skipBrandHeader, headers: extraHeaders, ...rest } =
    options;

  const headers = new Headers(extraHeaders);
  if (!headers.has("Content-Type") && rest.body) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  if (!skipBrandHeader) {
    const activeBrandId =
      brandIdOverride ?? useBrandStore.getState().activeBrand?.id ?? null;
    if (activeBrandId) {
      headers.set(BRAND_PROFILE_HEADER, activeBrandId);
    }
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers,
    cache: "no-store",
    signal: getBrandRequestSignal(),
  });

  if (!response.ok) {
    const mfaHeader = response.headers.get("X-MFA-Setup-Required");
    let detail = "Não foi possível concluir a solicitação.";
    try {
      const payload = (await response.json()) as { detail?: string };
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        detail = payload.detail;
      }
    } catch {
      // Keep executive fallback message.
    }
    throw new ApiRequestError(detail, response.status, mfaHeader);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
