import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const apiPort = Number(process.env.E2E_API_PORT ?? "4310");
const webPort = Number(process.env.E2E_WEB_PORT ?? "4311");
const externalBaseUrl = process.env.PLAYWRIGHT_BASE_URL;
const managesSyntheticServices = !externalBaseUrl;
const developmentRuntime = process.env.E2E_NEXT_DEV === "true";
const baseURL = externalBaseUrl ?? `http://127.0.0.1:${webPort}`;

if (
  !Number.isInteger(apiPort) ||
  apiPort < 1024 ||
  apiPort > 65_535 ||
  !Number.isInteger(webPort) ||
  webPort < 1024 ||
  webPort > 65_535 ||
  apiPort === webPort
) {
  throw new Error("E2E_API_PORT and E2E_WEB_PORT must be distinct, valid non-privileged ports.");
}

if (managesSyntheticServices) {
  // These credentials exist only in the disposable DEMO_MODE database started below.
  process.env.E2E_EMAIL = "admin@demo.gnn.local";
  process.env.E2E_PASSWORD = "DemoPassword!123";
  process.env.E2E_ALLOW_MUTATIONS = "true";
}

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? [["html"], ["github"]] : "list",
  use: {
    baseURL,
    trace: "on-first-retry",
    screenshot: "only-on-failure"
  },
  webServer: externalBaseUrl
    ? undefined
    : [
        {
          command: "node e2e/support/start-api.mjs",
          cwd: resolve(__dirname),
          env: {
            E2E_API_PORT: String(apiPort),
            E2E_WEB_PORT: String(webPort)
          },
          url: `http://127.0.0.1:${apiPort}/api/health`,
          reuseExistingServer: false,
          timeout: 180_000
        },
        {
          command:
            (developmentRuntime ? `npm run dev -- ` : `npm run build && npm run start -- `) +
            `--hostname 127.0.0.1 --port ${webPort}`,
          cwd: resolve(__dirname),
          env: {
            API_INTERNAL_URL: `http://127.0.0.1:${apiPort}/api`,
            E2E_USE_NEXT_START: developmentRuntime ? "false" : "true",
            E2E_NEXT_DEV: developmentRuntime ? "true" : "false",
            NEXT_PUBLIC_API_BASE_URL: "/api",
            NEXT_PUBLIC_DEMO_MODE: "true",
            ENFORCE_HTTPS_CSP: "false"
          },
          url: `http://127.0.0.1:${webPort}/login`,
          reuseExistingServer: false,
          timeout: 240_000
        }
      ],
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    {
      name: "mobile-chromium",
      testIgnore: /operational-flow\.spec\.ts/,
      use: { ...devices["Pixel 7"] }
    }
  ]
});
