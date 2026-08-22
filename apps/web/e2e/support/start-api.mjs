import { spawn } from "node:child_process";
import {
  existsSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  rmSync,
  writeFileSync
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const scriptDirectory = dirname(fileURLToPath(import.meta.url));
const repositoryRoot = resolve(scriptDirectory, "../../../..");
const apiDirectory = join(repositoryRoot, "apps", "api");
const apiPort = Number(process.env.E2E_API_PORT ?? "4310");
const webPort = Number(process.env.E2E_WEB_PORT ?? "4311");
const temporaryRoot = resolve(tmpdir());
const runtimePrefix = "gnn-editorial-e2e-";

// Remove dead temporary runtimes left by older versions of this harness.
for (const entry of readdirSync(temporaryRoot, { withFileTypes: true })) {
  if (!entry.isDirectory() || !entry.name.startsWith(runtimePrefix)) continue;
  const candidate = resolve(temporaryRoot, entry.name);
  if (dirname(candidate) !== temporaryRoot) continue;
  let ownerIsRunning = false;
  try {
    const ownerPid = Number(readFileSync(join(candidate, "owner.pid"), "utf8"));
    if (Number.isInteger(ownerPid) && ownerPid > 0) {
      process.kill(ownerPid, 0);
      ownerIsRunning = true;
    }
  } catch {
    ownerIsRunning = false;
  }
  if (!ownerIsRunning) {
    rmSync(candidate, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  }
}

// A file-backed disposable database gives concurrent request sessions separate
// SQLite connections. A shared in-memory StaticPool connection allows one E2E
// request thread to interfere with another request's transaction.
const runtimeDirectory = mkdtempSync(join(temporaryRoot, runtimePrefix));
const databasePath = join(runtimeDirectory, "e2e.sqlite3");
writeFileSync(join(runtimeDirectory, "owner.pid"), String(process.pid), "utf8");

function cleanupRuntime() {
  rmSync(runtimeDirectory, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}

const localPython =
  process.platform === "win32"
    ? join(repositoryRoot, ".venv", "Scripts", "python.exe")
    : join(repositoryRoot, ".venv", "bin", "python");
const python = process.env.E2E_PYTHON ?? (existsSync(localPython) ? localPython : "python");

const child = spawn(
  python,
  [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    String(apiPort)
  ],
  {
    cwd: apiDirectory,
    env: {
      ...process.env,
      APP_ENV: "test",
      DATABASE_URL: `sqlite:///${databasePath.replaceAll("\\", "/")}`,
      REDIS_URL: "",
      AUTO_CREATE_SCHEMA: "true",
      DEMO_MODE: "true",
      JWT_SECRET: "e2e-only-synthetic-secret-key-never-for-production",
      BOOTSTRAP_ADMIN_EMAIL: "admin@demo.gnn.local",
      BOOTSTRAP_ADMIN_PASSWORD: "DemoPassword!123",
      SESSION_COOKIE_SECURE: "false",
      CORS_ORIGINS: JSON.stringify([`http://127.0.0.1:${webPort}`]),
      YOUTUBE_API_KEY: "",
      YOUTUBE_OAUTH_CLIENT_ID: "",
      YOUTUBE_OAUTH_CLIENT_SECRET: "",
      TOKEN_ENCRYPTION_KEY: "",
      ADVANCED_DERIVED_METRICS_ENABLED: "false",
      SMTP_HOST: "",
      SMTP_USERNAME: "",
      SMTP_PASSWORD: "",
      SMTP_FROM_ADDRESS: "",
      REPORT_STORAGE_PATH: "",
      PYTHONUNBUFFERED: "1"
    },
    stdio: "inherit"
  }
);

let shuttingDown = false;
let forceTimer;

function stop(signal) {
  if (shuttingDown) return;
  shuttingDown = true;
  child.kill(signal);
  forceTimer = setTimeout(() => child.kill("SIGKILL"), 5_000);
  forceTimer.unref();
}

process.once("SIGINT", () => stop("SIGINT"));
process.once("SIGTERM", () => stop("SIGTERM"));

child.once("error", (error) => {
  cleanupRuntime();
  console.error(`Unable to start the isolated E2E API: ${error.message}`);
  process.exit(1);
});

child.once("exit", (code, signal) => {
  if (forceTimer) clearTimeout(forceTimer);
  cleanupRuntime();
  if (shuttingDown) {
    process.exit(0);
  }
  if (signal) {
    console.error(`The isolated E2E API stopped after receiving ${signal}.`);
  }
  process.exit(code ?? 1);
});
