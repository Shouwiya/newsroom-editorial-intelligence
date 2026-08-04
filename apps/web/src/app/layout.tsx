import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/app-shell";
import { apiGet } from "@/lib/api";
import type { AuthenticatedUser } from "@/lib/types";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Today | GNN Editorial Intelligence",
    template: "%s | GNN Editorial Intelligence"
  },
  description:
    "Competitive video intelligence and newsroom decision support for Gourmet News Network.",
  applicationName: "GNN Editorial Intelligence",
  robots: { index: false, follow: false }
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  colorScheme: "light dark",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f7f4ee" },
    { media: "(prefers-color-scheme: dark)", color: "#111417" }
  ]
};

export default async function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const userResult = await apiGet<AuthenticatedUser>("/auth/me");
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main-content">Skip to main content</a>
        <AppShell role={userResult.ok ? userResult.data.role : undefined}>{children}</AppShell>
      </body>
    </html>
  );
}
