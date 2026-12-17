import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";

export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url))
    }
  },
  test: {
    // Match scripts/verify.ps1 and avoid saturating local PCs with a jsdom
    // process per CPU while the development services are also running.
    maxWorkers: 2,
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    css: true,
    coverage: {
      reporter: ["text", "html"],
      exclude: ["src/app/**"]
    }
  }
});
