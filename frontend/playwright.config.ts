import { defineConfig, devices } from "@playwright/test"

/**
 * Arayüz duman testi: çalışan compose yığınına (gateway) karşı koşar; `make up` gerekir.
 * Ayrıntılı senaryolar API düzeyinde (tests/e2e, pytest).
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 20_000 },
  retries: 0,
  workers: 1,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.GATEWAY_URL || "http://localhost:8085",
    locale: "tr-TR",
    timezoneId: "Europe/Istanbul",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
})
