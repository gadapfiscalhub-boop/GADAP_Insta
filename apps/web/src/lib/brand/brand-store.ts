"use client";

import type { BrandSummary } from "@gadap/shared";
import { create } from "zustand";

export interface BrandNotificationItem {
  id: string;
  title: string;
  body: string;
  read: boolean;
}

export interface CommandPaletteResult {
  id: string;
  label: string;
  href: string;
}

interface BrandStoreState {
  activeBrand: BrandSummary | null;
  availableBrands: BrandSummary[];
  notifications: BrandNotificationItem[];
  commandQuery: string;
  commandResults: CommandPaletteResult[];
  memoryDrafts: Record<string, string>;
  setAvailableBrands: (brands: BrandSummary[]) => void;
  setActiveBrand: (brand: BrandSummary | null) => void;
  setNotifications: (items: BrandNotificationItem[]) => void;
  setCommandQuery: (query: string) => void;
  setCommandResults: (results: CommandPaletteResult[]) => void;
  setMemoryDraft: (key: string, value: string) => void;
  clearTransientBrandState: () => void;
  resetAll: () => void;
}

export const useBrandStore = create<BrandStoreState>((set) => ({
  activeBrand: null,
  availableBrands: [],
  notifications: [],
  commandQuery: "",
  commandResults: [],
  memoryDrafts: {},
  setAvailableBrands: (brands) => set({ availableBrands: brands }),
  setActiveBrand: (brand) => set({ activeBrand: brand }),
  setNotifications: (items) => set({ notifications: items }),
  setCommandQuery: (query) => set({ commandQuery: query }),
  setCommandResults: (results) => set({ commandResults: results }),
  setMemoryDraft: (key, value) =>
    set((state) => ({ memoryDrafts: { ...state.memoryDrafts, [key]: value } })),
  clearTransientBrandState: () =>
    set({
      notifications: [],
      commandQuery: "",
      commandResults: [],
      memoryDrafts: {},
    }),
  resetAll: () =>
    set({
      activeBrand: null,
      availableBrands: [],
      notifications: [],
      commandQuery: "",
      commandResults: [],
      memoryDrafts: {},
    }),
}));
