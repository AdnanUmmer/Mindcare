import { homedir } from "node:os";
import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

const WEB_PORT = 3100;
const API_PORT = 8001;
const isWindows = process.platform === "win32";
// The backend virtualenv lives outside OneDrive (see backend/README.md).
const python =
  process.env.E2E_PYTHON ??
  (isWindows ? path.join(homedir(), ".venvs", "mindcare", "Scripts", "python.exe") : "python");

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1, // one shared database; the journeys build on each other
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    timezoneId: "Asia/Kolkata",
    locale: "en-IN",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${python}" ../backend/tests/e2e_server.py`,
      url: `http://127.0.0.1:${API_PORT}/api/v1/auth/csrf/`,
      env: { E2E_API_PORT: String(API_PORT) },
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: "pipe",
    },
    {
      command: `npx next dev -p ${WEB_PORT} -H 127.0.0.1`,
      url: `http://127.0.0.1:${WEB_PORT}/login`,
      env: { API_ORIGIN: `http://127.0.0.1:${API_PORT}`, NEXT_TELEMETRY_DISABLED: "1" },
      timeout: 180_000,
      reuseExistingServer: false,
    },
  ],
});
