import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test, type Page, type TestInfo } from '@playwright/test';
import { account, cleanup, localAuth } from './local-auth';

async function shot(page: Page, info: TestInfo, name: string) {
  const notice = page.getByRole('button', { name: 'Cerrar aviso' });
  if (await notice.isVisible()) await notice.click();
  await expect(page.locator('vite-error-overlay')).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
    await page.screenshot({
      path: path.join(
        process.env.PEIN_E2E_SCREENSHOTS_DIR,
        `checkpoint-20-${name}-${info.project.name}.png`,
      ),
    });
}

async function call(page: Page, coach = false) {
  const details = page.locator('.training-details');
  await details.getByText('Detalles de la práctica', { exact: true }).click();
  await expect(details.getByText(/· Versión 1 ·/)).toBeVisible();
  await page.getByLabel('Tu hipótesis').fill('El proceso manual genera demoras.');
  if (coach) {
    await page.getByLabel('Coach durante la llamada').check();
  }
  await page.getByRole('button', { name: 'Practicar por texto', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible({
    timeout: 20_000,
  });
  if (!coach) {
    await page.getByLabel('Tu respuesta').fill('¿Cómo gestionáis actualmente el proceso?');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.locator('.transcript-turn')).toHaveCount(2, { timeout: 30_000 });
  }
  await page.getByRole('button', { name: 'Colgar', exact: true }).click();
  await page.getByRole('link', { name: 'Ver informe', exact: true }).click();
  await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible({
    timeout: 45_000,
  });
  await page.getByRole('link', { name: 'Ver evolución y repetir esta versión' }).click();
  await expect(page).toHaveTitle('Pein · Benchmarking');
}

test('repeats the sealed version after a new publication and separates assisted progress', async ({
  page,
  request,
}, info) => {
  test.setTimeout(240_000);
  const person = await account(request);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    const auth = localAuth();
    const token = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
      headers: auth.headers,
      data: { email: person.email, password: person.password },
    });
    const headers = { Authorization: `Bearer ${(await token.json()).access_token}` };
    const api = 'http://127.0.0.1:8000/v1';
    const orgResponse = await request.post(`${api}/organizations`, {
      headers,
      data: { name: 'Progreso observado', slug: `benchmark-${randomBytes(8).toString('hex')}` },
    });
    expect(orgResponse.status()).toBe(201);
    const org = (await orgResponse.json()).id;
    const created = await request.post(`${api}/organizations/${org}/scenarios`, {
      headers,
      data: {
        title: 'Descubrimiento repetido',
        description: 'Comprender el proceso antes de proponer.',
      },
    });
    expect(created.status()).toBe(201);
    const scenario = (await created.json()).id;
    const endpoint = `${api}/organizations/${org}/scenarios/${scenario}`;
    const published = await request.post(`${endpoint}/publish`, { headers, data: { revision: 1 } });
    expect(published.status()).toBe(201);
    const version = (await published.json()).id;
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByRole('link', { name: 'Mi progreso', exact: true }).click();
    await page.getByRole('link', { name: 'Mis benchmarks', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Tu primer benchmark empieza con una práctica' }),
    ).toBeVisible();
    await shot(page, info, 'empty');
    await page
      .locator('#main-content')
      .getByRole('link', { name: 'Entrenamiento', exact: true })
      .click();
    await page.getByRole('link', { name: /^Preparar llamada:/ }).click();
    await page.getByText('Detalles de la práctica', { exact: true }).click();
    await page.getByRole('link', { name: 'Ver mis intentos de esta versión' }).click();
    await expect(
      page.getByRole('heading', { name: 'Aún no hay resultados comparables' }),
    ).toBeVisible();
    await page.getByRole('link', { name: 'Repetir esta versión' }).click();
    await call(page);
    await expect(page.getByRole('heading', { name: 'Intento 1', exact: true })).toBeVisible();
    await shot(page, info, 'first');
    const draft = await request.get(endpoint, { headers });
    const next = await request.post(`${endpoint}/publish`, {
      headers,
      data: { revision: (await draft.json()).draft.revision },
    });
    expect(next.status()).toBe(201);
    expect((await next.json()).id).not.toBe(version);
    await page.getByRole('link', { name: 'Repetir esta versión' }).click();
    await expect(page).toHaveURL(new RegExp(`version=${version}`));
    await call(page);
    await expect(page.getByRole('heading', { name: 'Intento 2', exact: true })).toBeVisible();
    await expect(
      page.getByRole('region', { name: 'Evolución por condiciones' }).locator('article'),
    ).toHaveCount(1);
    await page.getByRole('table').scrollIntoViewIfNeeded();
    await shot(page, info, 'progress');
    await page.getByRole('link', { name: 'Repetir esta versión' }).click();
    await call(page, true);
    await expect(page.getByRole('heading', { name: 'Intento 3', exact: true })).toBeVisible();
    await expect(
      page.getByRole('region', { name: 'Evolución por condiciones' }).locator('article'),
    ).toHaveCount(2);
    await page
      .getByRole('heading', { name: 'Práctica asistida · Texto', exact: true })
      .scrollIntoViewIfNeeded();
    await shot(page, info, 'assisted');
    const archived = await request.patch(`${endpoint}/state`, {
      headers,
      data: { archived: true },
    });
    expect(archived.status()).toBe(200);
    await expect(page.getByRole('status').filter({ hasText: 'Escenario archivado' })).toBeVisible({
      timeout: 20_000,
    });
    await expect(page.getByRole('link', { name: 'Repetir esta versión' })).toHaveCount(0);
    await page
      .getByRole('status')
      .filter({ hasText: 'Escenario archivado' })
      .scrollIntoViewIfNeeded();
    await shot(page, info, 'archived');
    expect(errors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});
