import { expect, test } from '@playwright/test';
import { account, cleanup } from './local-auth';

test('authenticated shell navigates and adapts without horizontal overflow', async ({
  page,
  request,
}, info) => {
  const person = await account(request);
  try {
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible();

    const home = page.getByRole('link', { name: 'Inicio', exact: true });
    await expect(home).toHaveAttribute('aria-current', 'page');
    const navigation =
      info.project.name === 'mobile'
        ? page.getByRole('navigation', { name: 'Navegación móvil' })
        : page.getByRole('complementary', { name: 'Navegación principal' });
    const training = navigation.getByRole('link', {
      name: info.project.name === 'mobile' ? 'Entrenar' : 'Entrenamiento',
      exact: true,
    });
    await training.click();
    await expect(
      page.getByRole('heading', { name: 'Crea primero una organización', exact: true }),
    ).toBeVisible();
    await expect(training).toHaveAttribute('aria-current', 'page');

    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Mi perfil', exact: true })).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
  } finally {
    cleanup(person.id);
  }
});

test('PWA manifest, icons and service worker are available', async ({ page, request }, info) => {
  await page.goto('/status');
  const manifestHref = await page.locator('link[rel="manifest"]').getAttribute('href');
  expect(manifestHref).toBeTruthy();
  const manifestResponse = await request.get(new URL(manifestHref!, page.url()).toString());
  await expect(manifestResponse).toBeOK();
  const manifest = (await manifestResponse.json()) as {
    name: string;
    short_name: string;
    display: string;
    start_url: string;
    icons: Array<{ src: string; sizes: string; purpose?: string }>;
  };
  expect(manifest).toMatchObject({
    name: 'Pein',
    short_name: 'Pein',
    display: 'standalone',
    start_url: '/',
  });
  expect(manifest.icons.some((icon) => icon.sizes === '192x192')).toBe(true);
  expect(manifest.icons.some((icon) => icon.sizes === '512x512')).toBe(true);
  expect(manifest.icons.some((icon) => icon.purpose === 'maskable')).toBe(true);
  for (const icon of manifest.icons) {
    const iconResponse = await request.get(new URL(icon.src, manifestResponse.url()).toString());
    await expect(iconResponse).toBeOK();
  }
  await expect
    .poll(() =>
      page.evaluate(async () => {
        const registration = await navigator.serviceWorker.ready;
        return registration.scope;
      }),
    )
    .toContain('127.0.0.1:5173/');

  if (info.project.name === 'desktop') {
    const chromium = await page.context().newCDPSession(page);
    const { installabilityErrors } = await chromium.send('Page.getInstallabilityErrors');
    const appErrors = installabilityErrors.filter(({ errorId }) => errorId !== 'in-incognito');
    expect(appErrors).toEqual([]);
  }
});
