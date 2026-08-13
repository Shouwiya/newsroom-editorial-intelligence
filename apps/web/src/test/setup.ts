import "@testing-library/jest-dom/vitest";

// Node 26 exposes a configurable but undefined global localStorage unless it is
// started with a persistence file. Restore jsdom's isolated browser storage so
// tests never depend on or create a process-level storage file.
const testDom = (globalThis as typeof globalThis & {
  jsdom?: { window: Window };
}).jsdom;

if (typeof window.localStorage === "undefined" && testDom?.window.localStorage) {
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    value: testDom.window.localStorage
  });
}
