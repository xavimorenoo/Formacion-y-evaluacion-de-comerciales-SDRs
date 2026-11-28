import { fileURLToPath } from 'node:url';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { defineConfig, devices } from '@playwright/test';

const root = fileURLToPath(new URL('../', import.meta.url));
const channel = process.env.PEIN_E2E_CHANNEL ? { channel: process.env.PEIN_E2E_CHANNEL } : {};

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/pwa-production.spec.ts',
  outputDir: path.join(tmpdir(), 'pein-pwa-e2e', String(process.pid)),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  globalTimeout: process.env.CI ? 5 * 60 * 1000 : 0,
  expect: { timeout: process.env.CI ? 15_000 : 5_000 },
  reporter: 'list',
  use: { baseURL: 'http://127.0.0.1:4173', trace: 'off', screenshot: 'off', ...channel },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1365, height: 900 } },
    },
    { name: 'android-layout', use: { ...devices['Pixel 7'], defaultBrowserType: 'chromium' } },
    // Chromium emulates the layout; this does not claim WebKit or a physical iPhone.
    { name: 'ios-layout', use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium' } },
    { name: 'tablet-layout', use: { ...devices['iPad Mini'], defaultBrowserType: 'chromium' } },
  ],
  webServer: [
    {
      command: 'node scripts/tasks.mjs backend',
      cwd: root,
      url: 'http://127.0.0.1:8000/ready',
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        PEIN_LLM_PROVIDER: 'fake',
        PEIN_STT_PROVIDER: 'fake',
        PEIN_TTS_PROVIDER: 'fake',
        PEIN_CORS_ORIGINS: '["http://127.0.0.1:4173","http://127.0.0.1:5173"]',
      },
    },
    {
      command: 'npm run preview --workspace frontend -- --host 127.0.0.1 --port 4173 --strictPort',
      cwd: root,
      url: 'http://127.0.0.1:4173/install',
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
