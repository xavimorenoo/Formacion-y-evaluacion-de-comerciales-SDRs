import { expect, test } from '@playwright/test';

test('connects to the real API and allows the user to check again', async ({ page, request }) => {
  const runtimeErrors: string[] = [];
  page.on('pageerror', (error) => runtimeErrors.push(error.message));
  await expect
    .poll(async () => (await request.get('http://127.0.0.1:8000/ready')).status(), {
      timeout: 15_000,
    })
    .toBe(200);

  await page.goto('/status');
  await expect(page).toHaveTitle('Pein · Estado del servicio');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Estado del servicio.');
  await expect(page.getByRole('heading', { name: 'Backend conectado' })).toBeVisible();
  const refreshed = page.waitForResponse((response) => response.url().endsWith('/api/ready'));
  await page.getByRole('button', { name: 'Volver a comprobar' }).click();
  expect((await refreshed).ok()).toBe(true);
  await expect(page.getByRole('heading', { name: 'Backend conectado' })).toBeVisible();
  expect(runtimeErrors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});

test('shows a connection error and recovers when the API becomes available', async ({ page }) => {
  await page.route('**/api/ready', (route) => route.abort('failed'));
  await page.goto('/status');
  await expect(
    page.getByRole('heading', { name: 'No se puede conectar con el backend' }),
  ).toBeVisible();
  await page.unroute('**/api/ready');
  await page.getByRole('button', { name: 'Volver a comprobar' }).click();
  await expect(page.getByRole('heading', { name: 'Backend conectado' })).toBeVisible();
});

test('returns to the start from an unknown route', async ({ page }) => {
  await page.goto('/pagina-inexistente');
  await expect(page.getByRole('heading', { name: 'No encontramos esta página.' })).toBeVisible();
  await page.getByRole('link', { name: 'Volver al inicio' }).click();
  await expect(page.getByRole('heading', { name: 'Bienvenido a Pein.' })).toBeVisible();
});
