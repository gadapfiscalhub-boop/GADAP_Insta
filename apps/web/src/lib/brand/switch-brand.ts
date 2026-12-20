"use client";

import {
  ACTIVE_BRAND_STORAGE_KEY,
  BRAND_SYNC_CHANNEL,
  type BrandSummary,
  type BrandSyncMessage,
  purgeUserDrafts,
} from "@gadap/shared";
import type { QueryClient } from "@tanstack/react-query";
import { apiFetch } from "./api-client";
import { useBrandStore } from "./brand-store";
import { abortInFlightBrandRequests } from "./request-controller";

export interface RouterLike {
  refresh: () => void;
  replace: (href: string) => void;
}

export interface SwitchBrandOptions {
  nextBrand: BrandSummary;
  queryClient: QueryClient;
  router: RouterLike;
  accessToken?: string | null;
  broadcast?: boolean;
  audit?: boolean;
}

function postSyncMessage(message: BrandSyncMessage): void {
  if (typeof window === "undefined" || typeof BroadcastChannel === "undefined") {
    return;
  }
  const channel = new BroadcastChannel(BRAND_SYNC_CHANNEL);
  channel.postMessage(message);
  channel.close();
}

export async function switchBrand({
  nextBrand,
  queryClient,
  router,
  accessToken = null,
  broadcast = true,
  audit = true,
}: SwitchBrandOptions): Promise<void> {
  const previousBrandId = useBrandStore.getState().activeBrand?.id ?? null;

  // 1. Abort all in-flight HTTP requests for the previous brand
  abortInFlightBrandRequests();

  // 2. Cancel and wipe TanStack Query cache
  await queryClient.cancelQueries();
  queryClient.clear();

  // 3. Clear Zustand notifications, command palette state and in-memory drafts
  useBrandStore.getState().clearTransientBrandState();

  // 4. Activate the new brand in memory and localStorage pointer
  useBrandStore.getState().setActiveBrand(nextBrand);
  if (typeof window !== "undefined") {
    window.localStorage.setItem(ACTIVE_BRAND_STORAGE_KEY, nextBrand.id);
  }

  // 5. Notify backend audit history when authenticated token is available
  if (audit && accessToken) {
    try {
      await apiFetch("/api/v1/auth/brand-switch", {
        method: "POST",
        accessToken,
        brandIdOverride: nextBrand.id,
        body: JSON.stringify({
          target_brand_profile_id: nextBrand.id,
          previous_brand_profile_id: previousBrandId,
        }),
      });
    } catch {
      // Never block local context isolation if telemetry call fails offline
    }
  }

  // 6. Synchronize across open browser tabs
  if (broadcast) {
    postSyncMessage({
      type: "BRAND_SWITCHED",
      brandId: nextBrand.id,
      timestamp: Date.now(),
    });
  }

  // 7. Revalidate SSR routes under no-store policy
  router.refresh();
}

export interface CleanLogoutOptions {
  userId?: string | null;
  queryClient: QueryClient;
  router: RouterLike;
  broadcast?: boolean;
}

export async function performCleanLogout({
  userId = null,
  queryClient,
  router,
  broadcast = true,
}: CleanLogoutOptions): Promise<void> {
  abortInFlightBrandRequests();
  await queryClient.cancelQueries();
  queryClient.clear();
  useBrandStore.getState().resetAll();

  if (typeof window !== "undefined") {
    if (userId) {
      purgeUserDrafts(window.localStorage, userId);
    }
    window.localStorage.removeItem(ACTIVE_BRAND_STORAGE_KEY);
  }

  if (broadcast) {
    postSyncMessage({
      type: "LOGOUT",
      timestamp: Date.now(),
    });
  }

  router.replace("/acesso");
  router.refresh();
}
