import { fileURLToPath } from 'node:url';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { defineConfig, devices } from '@playwright/test';

const workspaceRoot = fileURLToPath(new URL('../', import.meta.url));

export default defineConfig({
  testDir: './e2e',
  testIgnore: '**/pwa-production.spec.ts',
  outputDir: path.join(tmpdir(), 'pein-e2e', String(process.pid)),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  globalTimeout: process.env.CI ? 20 * 60 * 1000 : 0,
  // CI includes real database reads and WebSocket authentication before the UI is ready.
  expect: { timeout: process.env.CI ? 15_000 : 5_000 },
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    trace: 'off',
    screenshot: 'off',
    ...(process.env.PEIN_E2E_CHANNEL ? { channel: process.env.PEIN_E2E_CHANNEL } : {}),
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1365, height: 900 } },
    },
    { name: 'mobile', use: { ...devices['Pixel 7'], defaultBrowserType: 'chromium' } },
  ],
  webServer: [
    {
      command: 'node scripts/tasks.mjs backend',
      cwd: workspaceRoot,
      url: 'http://127.0.0.1:8000/ready',
      env: { PEIN_LLM_PROVIDER: 'fake', PEIN_STT_PROVIDER: 'fake', PEIN_TTS_PROVIDER: 'fake' },
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: 'npm run dev:frontend',
      cwd: workspaceRoot,
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
    },
  ],
});
