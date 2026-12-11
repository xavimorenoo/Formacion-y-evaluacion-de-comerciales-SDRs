import { randomBytes } from 'node:crypto';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import { account, cleanup, cleanupEmail } from './local-auth';

async function screenshot(page: Page, name: string) {
  const directory = process.env.PEIN_E2E_ARTIFACT_DIR;
  if (!directory) return;
  if (!path.isAbsolute(directory))
    throw new Error('Screenshot output must be an external absolute path.');
  await mkdir(directory, { recursive: true });
  await page.screenshot({ path: path.join(directory, name + '.png') });
}

test('login, profile, organization, memory-only session and logout', async ({
  page,
  request,
}, info) => {
  const person = await account(request);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  try {
    await page.goto('/login');
    await expect(page.getByRole('heading', { name: 'Bienvenido a Pein.' })).toBeVisible();
    await screenshot(page, `cp3-${info.project.name}-login`);
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible();
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Mi perfil', exact: true })).toBeVisible();
    await page.getByLabel('Nombre visible').fill('Equipo de prueba');
    await page.getByRole('button', { name: 'Guardar perfil' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Perfil guardado.' })).toBeVisible();
    await page.getByText('Crear una organización', { exact: true }).click();
    await page
      .getByLabel('Nombre de la organización', { exact: true })
      .fill('Acme Sales de prueba');
    await page
      .getByLabel('Identificador de la organización', { exact: true })
      .fill(`e2e-${randomBytes(8).toString('hex')}`);
    await page.getByRole('button', { name: 'Crear organización', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Acme Sales de prueba', exact: true }),
    ).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Miembros', exact: true })).toBeVisible();
    await expect(
      page.locator('#main-content').getByRole('combobox', { name: 'Organización activa' }),
    ).not.toHaveValue('');
    await page.getByRole('link', { name: 'Pein, inicio', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Buenos días, Equipo.' })).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 0));
    const pwaNotice = page.getByRole('button', { name: 'Cerrar aviso' });
    if (await pwaNotice.isVisible()) await pwaNotice.click();
    await screenshot(page, 'cp4-' + info.project.name + '-home');
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await page.evaluate(() => window.scrollTo(0, 0));
    await screenshot(page, 'cp4-' + info.project.name + '-account');
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    ).toBe(true);
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Bienvenido a Pein.' })).toBeVisible();
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await expect(page.getByLabel('Nombre visible')).toHaveValue('Equipo de prueba');
    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    await expect(page.getByRole('heading', { name: 'Bienvenido a Pein.' })).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});

test('wrong password shows an error and protected page requires login', async ({
  page,
  request,
}) => {
  const person = await account(request);
  try {
    await page.goto('/account');
    await expect(page.getByRole('heading', { name: 'Bienvenido a Pein.' })).toBeVisible();
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill('wrong-password-for-negative-test');
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText('No se ha podido entrar');
  } finally {
    cleanup(person.id);
  }
});

test('registration creates a pending account and sends its confirmation email', async ({
  page,
  request,
}) => {
  const email = `pein-e2e-${randomBytes(10).toString('hex')}@example.test`;
  try {
    await page.goto('/login');
    await page.getByRole('button', { name: 'Crear una cuenta' }).click();
    await page.getByLabel('Correo electrónico').fill(email);
    await page.getByLabel('Contraseña').fill(randomBytes(24).toString('base64url'));
    await page.getByRole('button', { name: 'Crear cuenta', exact: true }).click();
    await expect(page.getByRole('status')).toContainText('Revisa tu correo');
    await expect
      .poll(async () => {
        const response = await request.get('http://127.0.0.1:15424/api/v1/messages');
        const body = (await response.json()) as {
          messages: Array<{ To: Array<{ Address: string }> }>;
        };
        return body.messages.some((message) =>
          message.To.some((recipient) => recipient.Address === email),
        );
      })
      .toBe(true);
  } finally {
    cleanupEmail(email);
  }
});
