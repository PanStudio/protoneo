import { defineConfig } from '@playwright/test'

// The smoke server serves the built UI (uv run --locked scripts/ui.py build first) and the real API
// with a scripted review panel on a fresh home directory. SMOKE_PORT lets parallel checkouts coexist.
const port = process.env.SMOKE_PORT ?? '5099'

export default defineConfig({
  testDir: 'tests/e2e',
  timeout: 180_000,
  retries: 0,
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    acceptDownloads: true,
    viewport: { width: 1440, height: 900 },
    launchOptions: process.env.PLAYWRIGHT_CHROME ? { executablePath: process.env.PLAYWRIGHT_CHROME } : {},
  },
  webServer: {
    command: 'uv run --locked python tests/e2e/smoke_server.py',
    url: `http://127.0.0.1:${port}/api/v1/health`,
    reuseExistingServer: false,
    timeout: 120_000,
    ignoreHTTPSErrors: true,
    stdout: 'pipe',
  },
})
