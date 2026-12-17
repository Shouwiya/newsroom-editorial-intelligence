import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";
import { AppShell } from "@/components/app-shell";
import { apiGet } from "@/lib/api";
import { createThemeBootstrapScript } from "@/lib/theme";
import type { AppSettings, AuthenticatedUser } from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import "./globals.css";
import "./workspace-design.css";

export const metadata: Metadata = {
  title: {
    default: "Today | Newsroom Editorial Intelligence",
    template: "%s | Newsroom Editorial Intelligence"
  },
  description:
    "Evidence-first competitive video intelligence and newsroom decision support.",
  applicationName: "Newsroom Editorial Intelligence",
  robots: { index: false, follow: false }
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  colorScheme: "light dark",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f3f5f7" },
    { media: "(prefers-color-scheme: dark)", color: "#0b0e12" }
  ]
};

export default async function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const [userResult, settingsResult, incomingHeaders] = await Promise.all([
    apiGet<AuthenticatedUser>("/auth/me"),
    apiGet<AppSettings>("/settings"),
    headers()
  ]);
  const nonce = incomingHeaders.get("x-nonce") ?? undefined;
  const defaultAppearance = settingsResult.ok && settingsResult.data.default_appearance === "light"
    ? "light"
    : "dark";
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          nonce={nonce}
          suppressHydrationWarning
          dangerouslySetInnerHTML={{
            __html: createThemeBootstrapScript(defaultAppearance)
          }}
        />
      </head>
      <body>
        <a className="skip-link" href="#main-content">Skip to main content</a>
        <AppShell
          role={userResult.ok ? userResult.data.role : undefined}
          tenantId={userResult.ok ? userResult.data.organization_id : undefined}
          organizationName={settingsResult.ok ? settingsResult.data.organization_name : undefined}
          brandingName={settingsResult.ok ? settingsResult.data.branding_name : undefined}
          brandingAccent={settingsResult.ok ? settingsResult.data.branding_accent : undefined}
          brandingLogoDataUrl={settingsResult.ok ? settingsResult.data.branding_logo_data_url : undefined}
          defaultAppearance={defaultAppearance}
          timezone={settingsResult.ok ? settingsResult.data.timezone : undefined}
          derivedAnalyticsEnabled={
            settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data)
          }
        >
          {children}
        </AppShell>
      </body>
    </html>
  );
}
