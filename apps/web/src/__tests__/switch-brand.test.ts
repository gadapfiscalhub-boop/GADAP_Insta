import {
  ACTIVE_BRAND_STORAGE_KEY,
  BRAND_SYNC_CHANNEL,
  buildDraftStorageKey,
  type BrandSummary,
} from "@gadap/shared";
import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useBrandStore } from "@/lib/brand/brand-store";
import { getBrandRequestSignal } from "@/lib/brand/request-controller";
import { performCleanLogout, switchBrand } from "@/lib/brand/switch-brand";

const postedMessages: Array<{ channel: string; payload: unknown }> = [];

class FakeBroadcastChannel {
  name: string;
  constructor(name: string) {
    this.name = name;
  }
  postMessage(payload: unknown) {
    postedMessages.push({ channel: this.name, payload });
  }
  addEventListener() {}
  removeEventListener() {}
  close() {}
}

const brandA: BrandSummary = {
  id: "brand-a-id",
  organizationId: "org-1",
  slug: "marca-a",
  displayName: "Marca A",
  industrySegment: null,
  timezone: "America/Sao_Paulo",
  strictFourEyes: true,
  status: "ACTIVE",
  role: "EDITOR",
  roleLabel: "Produtor de Conteúdo",
};

const brandB: BrandSummary = {
  ...brandA,
  id: "brand-b-id",
  slug: "marca-b",
  displayName: "Marca B",
};

describe("Clean brand switching and draft isolation", () => {
  beforeEach(() => {
    postedMessages.length = 0;
    window.localStorage.clear();
    useBrandStore.getState().resetAll();
    vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
  });

  it("aborts in-flight requests, wipes caches, broadcasts and refreshes router", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(["content", brandA.id], [{ id: "1" }]);

    const store = useBrandStore.getState();
    store.setActiveBrand(brandA);
    store.setNotifications([{ id: "n1", title: "Aviso", body: "Texto", read: false }]);
    store.setCommandQuery("busca anterior");
    store.setCommandResults([{ id: "r1", label: "Item", href: "/item" }]);
    store.setMemoryDraft("draft-key", "rascunho marca A");

    const previousSignal = getBrandRequestSignal();
    const router = { refresh: vi.fn(), replace: vi.fn() };

    await switchBrand({ nextBrand: brandB, queryClient, router, accessToken: null });

    expect(previousSignal.aborted).toBe(true);
    expect(queryClient.getQueryData(["content", brandA.id])).toBeUndefined();

    const nextState = useBrandStore.getState();
    expect(nextState.activeBrand?.id).toBe(brandB.id);
    expect(nextState.notifications).toHaveLength(0);
    expect(nextState.commandQuery).toBe("");
    expect(nextState.commandResults).toHaveLength(0);
    expect(nextState.memoryDrafts).toEqual({});

    expect(window.localStorage.getItem(ACTIVE_BRAND_STORAGE_KEY)).toBe(brandB.id);
    expect(postedMessages).toHaveLength(1);
    expect(postedMessages[0]?.channel).toBe(BRAND_SYNC_CHANNEL);
    expect(router.refresh).toHaveBeenCalledTimes(1);
  });

  it("partitions local drafts by user/brand/item and purges only current user on logout", async () => {
    const keyUser1A = buildDraftStorageKey("user-1", "brand-a", "item-1");
    const keyUser1B = buildDraftStorageKey("user-1", "brand-b", "item-2");
    const keyUser2A = buildDraftStorageKey("user-2", "brand-a", "item-3");

    expect(keyUser1A).toBe("draft:user-1:brand-a:item-1");

    window.localStorage.setItem(keyUser1A, "texto 1");
    window.localStorage.setItem(keyUser1B, "texto 2");
    window.localStorage.setItem(keyUser2A, "texto 3");
    window.localStorage.setItem(ACTIVE_BRAND_STORAGE_KEY, "brand-a");

    const queryClient = new QueryClient();
    const router = { refresh: vi.fn(), replace: vi.fn() };

    await performCleanLogout({ userId: "user-1", queryClient, router });

    expect(window.localStorage.getItem(keyUser1A)).toBeNull();
    expect(window.localStorage.getItem(keyUser1B)).toBeNull();
    expect(window.localStorage.getItem(keyUser2A)).toBe("texto 3");
    expect(window.localStorage.getItem(ACTIVE_BRAND_STORAGE_KEY)).toBeNull();
    expect(router.replace).toHaveBeenCalledWith("/acesso");
  });
});
