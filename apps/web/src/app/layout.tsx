import type { Metadata } from "next";
import type { ReactNode } from "react";
import { EnvironmentBanner } from "@/components/layout/EnvironmentBanner";
import { AppProviders } from "@/components/providers/AppProviders";
import "./globals.css";

export const metadata: Metadata = {
  title: "GADAP Studio — Orquestração Editorial Multi-Marca",
  description:
    "Plataforma executiva de orquestração editorial, aprovações, agendamento seguro e fechamento financeiro.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR">
      <body className="antialiased">
        <EnvironmentBanner />
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
