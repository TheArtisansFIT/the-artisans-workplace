import { defineConfig } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '..', '..')
const isWindows = process.platform === 'win32'
const pythonBin = isWindows
  ? path.join(repoRoot, 'src', 'backend', 'venv', 'Scripts', 'python.exe')
  : 'python3'

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  expect: {
    timeout: 10_000,
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:5173',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    headless: true,
    // Use pre-installed Edge on Windows when no bundled Chromium is downloaded,
    // or override via PLAYWRIGHT_CHANNEL (e.g., "chrome" or "" for bundled Chromium).
    channel: process.env.PLAYWRIGHT_CHANNEL ?? (isWindows ? 'msedge' : undefined),
  },
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : [
        {
          command: `"${pythonBin}" -m flask --app src.backend.app:create_app run --host 127.0.0.1 --port 5000`,
          cwd: repoRoot,
          url: 'http://127.0.0.1:5000/health',
          reuseExistingServer: true,
          timeout: 30_000,
          env: {
            ...process.env,
            PYTHONPATH: `${repoRoot}${path.delimiter}${path.join(repoRoot, 'src')}`,
            USER_STORE: 'memory',
            SEED_DEMO_USER: 'false',
            PUBLIC_APP_URL: 'http://127.0.0.1:5173',
            CORS_ORIGINS: 'http://127.0.0.1:5173,http://localhost:5173',
          },
        },
        {
          command: 'npm run dev -- --host 127.0.0.1 --port 5173',
          cwd: __dirname,
          url: 'http://127.0.0.1:5173/login',
          reuseExistingServer: true,
          timeout: 30_000,
        },
      ],
})
