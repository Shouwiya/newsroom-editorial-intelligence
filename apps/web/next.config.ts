import { existsSync } from "node:fs";
import { resolve } from "node:path";
import type { NextConfig } from "next";

const monorepoRoot = resolve(process.cwd(), "../..");
const turbopackRoot = existsSync(resolve(monorepoRoot, "package-lock.json"))
  ? monorepoRoot
  : process.cwd();

const nextConfig: NextConfig = {
  ...(process.env.NEI_METADATA_DEMO === "true" ? { distDir: ".next-real-metadata" } : {}),
  ...(process.env.NEI_AI_BETA === "true" ? { distDir: ".next-ai-beta" } : {}),
  ...(process.env.NEI_STRESS_TEST === "true" ? { distDir: ".next-stress" } : {}),
  ...(process.env.E2E_NEXT_DEV === "true" ? { distDir: ".next/e2e-dev" } : {}),
  ...(process.env.E2E_USE_NEXT_START === "true"
    ? {}
    : { output: "standalone" as const }),
  poweredByHeader: false,
  reactStrictMode: true,
  allowedDevOrigins: ["127.0.0.1", "localhost", ...(process.env.NEI_METADATA_DEMO === "true" ? ["127.0.0.4"] : []), ...(process.env.NEI_AI_BETA === "true" ? ["127.0.0.3"] : []), ...(process.env.NEI_STRESS_TEST === "true" ? ["127.0.0.2"] : [])],
  turbopack: {
    root: turbopackRoot
  },
  async rewrites() {
    const target = (
      process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000/api"
    ).replace(/\/+$/, "");
    return [{ source: "/api/:path*", destination: `${target}/:path*` }];
  },
  async headers() {
    const hsts =
      process.env.APP_ENV === "production" &&
      process.env.PUBLIC_APP_URL?.startsWith("https://")
        ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]
        : [];
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          { key: "Cross-Origin-Resource-Policy", value: "same-site" },
          ...hsts
        ]
      }
    ];
  }
};

export default nextConfig;
