import { createHash, randomBytes } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { expect, test, type Page, type TestInfo } from '@playwright/test';
import { account, cleanup, localAuth } from './local-auth';

async function shot(page: Page, info: TestInfo, name: string) {
  if (name === 'call-preserved') {
    const input = (await page.getByLabel('Tu respuesta').boundingBox())!;
    const counter = (await page.locator('.composer-count').boundingBox())!;
    expect(counter.y).toBeGreaterThanOrEqual(input.y);
    expect(counter.y + counter.height).toBeLessThanOrEqual(input.y + input.height);
  }
  await expect(page.locator('vite-error-overlay')).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
    await page.screenshot({
      path: path.join(
        process.env.PEIN_E2E_SCREENSHOTS_DIR,
        `checkpoint-21-${name}-${info.project.name}.png`,
      ),
    });
}

async function controlled(page: Page) {
  await page.goto('/install');
  await expect(page).toHaveTitle('Pein · Instalar y conexión');
  await expect
    .poll(
      () =>
        page.evaluate(async () =>
          Boolean((await navigator.serviceWorker.getRegistration())?.active),
        ),
      { timeout: 25_000 },
    )
    .toBe(true);
  await page.reload();
  await expect
    .poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller)), {
      timeout: 25_000,
    })
    .toBe(true);
}

test('production shell installs, cold-starts offline, rejects private fallbacks and recovers', async ({
  page,
  context,
  request,
}, info) => {
  test.setTimeout(100_000);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await controlled(page);
  await expect(
    page.getByRole('heading', { name: 'Tu espacio, también como aplicación.' }),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'iPhone y iPad' })).toBeVisible();
  const manifest = await (await request.get('/manifest.webmanifest')).json();
  expect(manifest).toMatchObject({
    id: '/',
    name: 'Pein',
    start_url: '/',
    scope: '/',
    display: 'standalone',
  });
  for (const icon of manifest.icons as Array<{ src: string }>)
    expect((await request.get(`/${icon.src}`)).ok()).toBe(true);
  if (info.project.name === 'desktop') {
    const cdp = await context.newCDPSession(page);
    const result = await cdp.send('Page.getInstallabilityErrors');
    expect(result.installabilityErrors.filter((item) => item.errorId !== 'in-incognito')).toEqual(
      [],
    );
  }
  await shot(page, info, 'install');
  const viewport = page.viewportSize()!;
  if (info.project.name !== 'desktop') {
    await page.setViewportSize({ width: viewport.height, height: viewport.width });
    await shot(page, info, 'landscape');
    await page.setViewportSize(viewport);
  }
  const privateRequests: string[] = [];
  page.on('request', (req) => {
    const pathname = new URL(req.url()).pathname;
    if (pathname.startsWith('/api/') && pathname !== '/api/v1/auth/config')
      privateRequests.push(req.url());
  });
  await context.setOffline(true);
  await page.goto('/app/benchmarks/offline-check');
  await expect(page).toHaveTitle('Pein · Sin conexión');
  await expect(
    page.getByRole('heading', { name: 'Necesitas conexión para continuar.' }),
  ).toBeVisible();
  expect(privateRequests).toEqual([]);
  await shot(page, info, 'offline');
  expect(
    await page.evaluate(async () => {
      try {
        await fetch('/api/v1/organizations', { cache: 'no-store' });
        return true;
      } catch {
        return false;
      }
    }),
  ).toBe(false);
  const apiPage = await context.newPage();
  await expect(apiPage.goto('/api/v1/organizations')).rejects.toThrow();
  await apiPage.close();
  const cached = await page.evaluate(async () =>
    (
      await Promise.all(
        (await caches.keys()).map(async (name) =>
          (await (await caches.open(name)).keys()).map((req) => req.url),
        ),
      )
    ).flat(),
  );
  expect(cached.length).toBeGreaterThan(10);
  expect(
    cached.every(
      (url) =>
        new URL(url).origin === locationOrigin() &&
        !/^\/(?:api|v1|auth|rest|storage|functions)(?:\/|$)/.test(new URL(url).pathname),
    ),
  ).toBe(true);
  await context.setOffline(false);
  await page.getByRole('button', { name: 'Volver a intentar' }).click();
  await expect(page.getByRole('button', { name: 'Entrar', exact: true })).toBeVisible({
    timeout: 20_000,
  });
  // A false offline hint must not prevent an actual successful bootstrap.
  await page.addInitScript(() => Object.defineProperty(navigator, 'onLine', { get: () => false }));
  await page.reload();
  await expect(page.getByRole('button', { name: 'Entrar', exact: true })).toBeVisible({
    timeout: 20_000,
  });
  expect(errors).toEqual([]);
});

function locationOrigin() {
  return 'http://127.0.0.1:4173';
}

test('a real worker update reloads only the consenting tab and preserves a live call', async ({
  page,
  request,
}, info) => {
  test.setTimeout(180_000);
  const dist = fileURLToPath(new URL('../dist/', import.meta.url));
  const htmlPath = path.join(dist, 'index.html');
  const workerPath = path.join(dist, 'sw.js');
  const originalHtml = readFileSync(htmlPath, 'utf8');
  const originalWorker = readFileSync(workerPath, 'utf8');
  const person = await account(request);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    await controlled(page);
    const auth = localAuth();
    const signed = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
      headers: auth.headers,
      data: { email: person.email, password: person.password },
    });
    const headers = { Authorization: `Bearer ${(await signed.json()).access_token}` };
    const api = 'http://127.0.0.1:8000/v1';
    const orgResponse = await request.post(`${api}/organizations`, {
      headers,
      data: { name: 'Práctica sin interrupciones', slug: `pwa-${randomBytes(8).toString('hex')}` },
    });
    expect(orgResponse.status()).toBe(201);
    const org = (await orgResponse.json()).id;
    const created = await request.post(`${api}/organizations/${org}/scenarios`, {
      headers,
      data: { title: 'Práctica durante actualización', description: 'Escuchar antes de proponer.' },
    });
    expect(created.status()).toBe(201);
    const scenario = (await created.json()).id;
    expect(
      (
        await request.post(`${api}/organizations/${org}/scenarios/${scenario}/publish`, {
          headers,
          data: { revision: 1 },
        })
      ).status(),
    ).toBe(201);
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    const helpTab = page.waitForEvent('popup');
    await page
      .getByRole('link', { name: 'Instalar y conexión (nueva pestaña)', exact: true })
      .click();
    const updater = await helpTab;
    updater.on('pageerror', (error) => errors.push(error.message));
    updater.on('console', (message) => {
      if (['error', 'warning'].includes(message.type())) errors.push(message.text());
    });
    await controlled(updater);
    await page
      .getByRole('link', { name: /^Entrena/ })
      .first()
      .click();
    await page.getByRole('link', { name: 'Preparar llamada', exact: true }).click();
    await page
      .getByLabel('¿Cuál es tu hipótesis de dolor?')
      .fill('El proceso manual genera demoras.');
    await page.getByRole('button', { name: 'Iniciar llamada', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible({
      timeout: 20_000,
    });
    const draft = 'Mi apertura todavía no enviada';
    await page.getByLabel('Tu respuesta').fill(draft);
    const callUrl = page.url();
    // Model an atomic public release using the real generated worker and a new
    // index revision. No SW events, API responses or application code are mocked.
    const nextHtml = originalHtml.replace(
      '</head>',
      '<meta name="pein-test-release" content="B"></head>',
    );
    const revision = createHash('md5').update(nextHtml).digest('hex');
    const nextWorker = originalWorker.replace(
      /(\{url:"index\.html",revision:")[^"]+("\})/,
      `$1${revision}$2`,
    );
    expect(nextWorker).not.toBe(originalWorker);
    writeFileSync(htmlPath, nextHtml);
    writeFileSync(workerPath, nextWorker);
    await expect(updater.getByRole('button', { name: 'Buscar actualizaciones' })).toBeEnabled({
      timeout: 15_000,
    });
    await updater.getByRole('button', { name: 'Buscar actualizaciones' }).click();
    await expect(updater.getByRole('button', { name: 'Aplicar actualización' })).toBeVisible({
      timeout: 25_000,
    });
    await updater
      .getByRole('heading', { name: 'Actualizaciones a tu ritmo' })
      .scrollIntoViewIfNeeded();
    await shot(updater, info, 'update');
    expect(page.url()).toBe(callUrl);
    await expect(page.getByLabel('Tu respuesta')).toHaveValue(draft);
    await expect(page.getByRole('complementary', { name: 'Estado de la aplicación' })).toHaveCount(
      0,
    );
    let accepted = false;
    updater.once('dialog', (dialog) => {
      accepted = true;
      void dialog.accept();
    });
    await updater.getByRole('button', { name: 'Aplicar actualización' }).click();
    await expect(updater.locator('meta[name="pein-test-release"]')).toHaveAttribute(
      'content',
      'B',
      { timeout: 25_000 },
    );
    expect(accepted).toBe(true);
    expect(page.url()).toBe(callUrl);
    await expect(page.getByLabel('Tu respuesta')).toHaveValue(draft);
    await page.getByLabel('Tu respuesta').fill('¿Cómo gestionáis actualmente este proceso?');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.locator('.transcript-turn')).toHaveCount(2, { timeout: 20_000 });
    await shot(page, info, 'call-preserved');
    await page.getByRole('button', { name: 'Finalizar llamada', exact: true }).click();
    await page.getByRole('link', { name: 'Entrenamiento', exact: true }).click();
    await expect(
      page.getByRole('complementary', { name: 'Estado de la aplicación' }),
    ).toBeVisible();
    // Auth was used over the production proxy, but neither tokens nor private
    // responses are persisted by the worker or by the in-memory auth adapter.
    const storage = await page.evaluate(async () => ({
      local: Object.keys(localStorage),
      session: Object.keys(sessionStorage),
      urls: (
        await Promise.all(
          (await caches.keys()).map(async (name) =>
            (await (await caches.open(name)).keys()).map((req) => req.url),
          ),
        )
      ).flat(),
    }));
    expect(storage.local).toEqual([]);
    expect(storage.session).toEqual([]);
    expect(
      storage.urls.every(
        (url) =>
          new URL(url).origin === locationOrigin() && !new URL(url).pathname.startsWith('/api'),
      ),
    ).toBe(true);
    expect(errors).toEqual([]);
    await updater.close();
  } finally {
    writeFileSync(htmlPath, originalHtml);
    writeFileSync(workerPath, originalWorker);
    cleanup(person.id);
  }
});
