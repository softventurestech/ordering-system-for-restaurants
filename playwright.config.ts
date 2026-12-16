import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests/e2e",
  workers: 1,
  retries: 0,
  timeout: 90000,
  expect: { timeout: 15000 },
  use: {
    baseURL: process.env.E2E_ORIGIN || "http://localhost:3051",
    channel: process.env.E2E_BROWSER_CHANNEL || "chrome",
    headless: true,
    trace: "off",
    screenshot: "off",
  },
});
