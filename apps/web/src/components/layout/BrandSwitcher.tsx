"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Building2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useBrandStore } from "@/lib/brand/brand-store";
import { switchBrand } from "@/lib/brand/switch-brand";

export function BrandSwitcher({ accessToken = null }: { accessToken?: string | null }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const activeBrand = useBrandStore((state) => state.activeBrand);
  const availableBrands = useBrandStore((state) => state.availableBrands);

  if (availableBrands.length === 0) {
    return null;
  }

  async function handleChange(event: React.ChangeEvent<HTMLSelectElement>) {
    const nextBrand = availableBrands.find((b) => b.id === event.target.value);
    if (!nextBrand || nextBrand.id === activeBrand?.id) {
      return;
    }
    await switchBrand({ nextBrand, queryClient, router, accessToken });
  }

  return (
    <div className="flex items-center gap-2">
      <Building2 className="h-4 w-4 text-slate-500" aria-hidden="true" />
      <label htmlFor="active-brand-switcher" className="sr-only">
        Marca ativa
      </label>
      <select
        id="active-brand-switcher"
        value={activeBrand?.id ?? ""}
        onChange={handleChange}
        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-900 shadow-xs transition hover:border-slate-400"
      >
        {!activeBrand && <option value="">Selecionar marca</option>}
        {availableBrands.map((brand) => (
          <option key={brand.id} value={brand.id}>
            {brand.displayName} ({brand.timezone})
          </option>
        ))}
      </select>
    </div>
  );
}
