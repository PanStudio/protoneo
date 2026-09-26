import { defineConfig } from '@playwright/test'

// The smoke server serves the built UI (uv run --locked scripts/ui.py build first) and the real API
// with a scripted review panel on a fresh home directory.
export default defineConfig({
  testDir: 'tests/e2e',
  timeout: 180_000,
  retries: 0,
  use: {
    baseURL: 'http://127.0.0.1:5099',
    acceptDownloads: true,
    viewport: { width: 1440, height: 900 },
    launchOptions: process.env.PLAYWRIGHT_CHROME ? { executablePath: process.env.PLAYWRIGHT_CHROME } : {},
  },
  webServer: {
    command: 'uv run --locked python tests/e2e/smoke_server.py',
    url: 'http://127.0.0.1:5099/api/v1/health',
    reuseExistingServer: false,
    timeout: 120_000,
    ignoreHTTPSErrors: true,
    stdout: 'pipe',
  },
})
