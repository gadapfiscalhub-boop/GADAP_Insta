export const BRAND_PROFILE_HEADER = "X-Brand-Profile-Id";
export const BRAND_SYNC_CHANNEL = "gadap-brand-context";
export const MFA_ONBOARDING_PATH = "/acesso/configurar-mfa";
export const ACTIVE_BRAND_STORAGE_KEY = "gadap:active-brand-id";
export const DRAFT_STORAGE_PREFIX = "draft:";

export type BrandSyncMessage =
  | {
      type: "BRAND_SWITCHED";
      brandId: string;
      timestamp: number;
    }
  | {
      type: "LOGOUT";
      timestamp: number;
    };

export function hasVerifiedTwoFactor(aal: string | null | undefined): boolean {
  return aal === "aal2";
}

export function buildDraftStorageKey(
  userId: string,
  brandId: string,
  itemId: string,
): string {
  return `${DRAFT_STORAGE_PREFIX}${userId}:${brandId}:${itemId}`;
}

export function purgeUserDrafts(
  storage: Pick<Storage, "length" | "key" | "removeItem">,
  userId: string,
): number {
  const prefix = `${DRAFT_STORAGE_PREFIX}${userId}:`;
  const toRemove: string[] = [];
  for (let i = 0; i < storage.length; i += 1) {
    const key = storage.key(i);
    if (key && key.startsWith(prefix)) {
      toRemove.push(key);
    }
  }
  for (const key of toRemove) {
    storage.removeItem(key);
  }
  return toRemove.length;
}

export function purgeBrandDrafts(
  storage: Pick<Storage, "length" | "key" | "removeItem">,
  userId: string,
  brandId: string,
): number {
  const prefix = `${DRAFT_STORAGE_PREFIX}${userId}:${brandId}:`;
  const toRemove: string[] = [];
  for (let i = 0; i < storage.length; i += 1) {
    const key = storage.key(i);
    if (key && key.startsWith(prefix)) {
      toRemove.push(key);
    }
  }
  for (const key of toRemove) {
    storage.removeItem(key);
  }
  return toRemove.length;
}
