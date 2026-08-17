import { spawn } from "node:child_process";
import { accessSync, constants } from "node:fs";
import { join } from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const repositoryRoot = fileURLToPath(new URL("..", import.meta.url));
const apiRoot = join(repositoryRoot, "apps", "api");
const python = join(
  repositoryRoot,
  ".venv",
  process.platform === "win32" ? "Scripts" : "bin",
  process.platform === "win32" ? "python.exe" : "python",
);
const npm = process.platform === "win32" ? "npm.cmd" : "npm";

try {
  accessSync(python, constants.X_OK);
} catch {
  console.error(
    `[dev:local] Python environment not found at ${python}. Create .venv and install apps/api[dev] first.`,
  );
  process.exit(1);
}

const environment = {
  ...process.env,
  APP_ENV: "development",
  API_INTERNAL_URL: "http://127.0.0.1:8000/api",
  NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8000/api",
  DATABASE_URL: "sqlite+pysqlite:///./gnn_dev.sqlite3",
  DATABASE_WORKER_MODE: "true",
  REDIS_URL: "",
  REPORT_STORAGE_PATH: "./reports",
};

const definitions = [
  {
    name: "api",
    command: python,
    args: ["-m", "uvicorn", "app.main:app", "--reload", "--port", "8000"],
    cwd: apiRoot,
  },
  {
    name: "worker",
    command: python,
    args: ["-m", "app.local_worker", "--with-scheduler"],
    cwd: apiRoot,
  },
  {
    name: "web",
    command: npm,
    args: ["run", "dev", "--workspace", "@gnn/web"],
    cwd: repositoryRoot,
  },
];

const children = new Map();
let shuttingDown = false;
let requestedExitCode = 0;
let forceExitTimer;

function stopChild(child, signal) {
  if (child.exitCode !== null || child.signalCode !== null || child.pid === undefined) {
    return;
  }
  try {
    if (process.platform === "win32") {
      child.kill(signal);
    } else {
      process.kill(-child.pid, signal);
    }
  } catch (error) {
    if (error?.code !== "ESRCH") {
      console.error(`[dev:local] Failed to stop process ${child.pid}:`, error);
    }
  }
}

function shutdown(exitCode = 0) {
  if (shuttingDown) {
    return;
  }
  shuttingDown = true;
  requestedExitCode = exitCode;
  for (const child of children.values()) {
    stopChild(child, "SIGTERM");
  }
  forceExitTimer = setTimeout(() => {
    for (const child of children.values()) {
      stopChild(child, "SIGKILL");
    }
    process.exit(requestedExitCode);
  }, 5_000);
}

for (const definition of definitions) {
  console.log(`[dev:local] Starting ${definition.name}...`);
  const child = spawn(definition.command, definition.args, {
    cwd: definition.cwd,
    env: environment,
    stdio: "inherit",
    detached: process.platform !== "win32",
  });
  children.set(definition.name, child);

  child.on("error", (error) => {
    console.error(`[dev:local] ${definition.name} failed to start:`, error);
    shutdown(1);
  });
  child.on("exit", (code, signal) => {
    children.delete(definition.name);
    if (!shuttingDown) {
      console.error(
        `[dev:local] ${definition.name} stopped unexpectedly (${signal ?? `exit ${code ?? 1}`}).`,
      );
      shutdown(code && code > 0 ? code : 1);
      return;
    }
    if (children.size === 0) {
      clearTimeout(forceExitTimer);
      process.exit(requestedExitCode);
    }
  });
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));
