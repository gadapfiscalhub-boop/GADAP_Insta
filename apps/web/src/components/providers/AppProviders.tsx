"use client";

import {
  BRAND_SYNC_CHANNEL,
  type BrandSyncMessage,
} from "@gadap/shared";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useBrandStore } from "@/lib/brand/brand-store";
import { abortInFlightBrandRequests } from "@/lib/brand/request-controller";

export function AppProviders({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 0,
            gcTime: 60_000,
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      }),
  );

  useEffect(() => {
    if (typeof window === "undefined" || typeof BroadcastChannel === "undefined") {
      return;
    }
    const channel = new BroadcastChannel(BRAND_SYNC_CHANNEL);
    const onMessage = (event: MessageEvent<BrandSyncMessage>) => {
      const payload = event.data;
      if (!payload) {
        return;
      }
      if (payload.type === "BRAND_SWITCHED") {
        abortInFlightBrandRequests();
        void queryClient.cancelQueries();
        queryClient.clear();
        const store = useBrandStore.getState();
        store.clearTransientBrandState();
        const nextBrand = store.availableBrands.find((b) => b.id === payload.brandId) ?? null;
        if (nextBrand) {
          store.setActiveBrand(nextBrand);
        }
        router.refresh();
      } else if (payload.type === "LOGOUT") {
        abortInFlightBrandRequests();
        void queryClient.cancelQueries();
        queryClient.clear();
        useBrandStore.getState().resetAll();
        router.replace("/acesso");
        router.refresh();
      }
    };

    channel.addEventListener("message", onMessage);
    return () => {
      channel.removeEventListener("message", onMessage);
      channel.close();
    };
  }, [queryClient, router]);

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
