import path from 'node:path';
import { expect, test } from '@playwright/test';
import { account, cleanup, localAuth } from './local-auth';

test('stored profile markup renders as text and cannot execute or persist credentials', async ({
  page,
  request,
}, info) => {
  const person = await account(request);
  const payload = '<svg/onload=alert(7)>';
  const errors: string[] = [];
  const dialogs: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('dialog', (dialog) => {
    dialogs.push(dialog.message());
    void dialog.dismiss();
  });
  try {
    const auth = localAuth();
    const signed = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
      headers: auth.headers,
      data: { email: person.email, password: person.password },
    });
    expect(signed.status()).toBe(200);
    const token = (await signed.json()).access_token as string;
    expect(
      (
        await request.patch('http://127.0.0.1:8000/v1/me', {
          headers: { Authorization: `Bearer ${token}` },
          data: { display_name: payload },
        })
      ).status(),
    ).toBe(200);
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toContainText(payload);
    await expect(page).toHaveTitle('Pein · Inicio');
    await expect(page).toHaveURL(/\/app/);
    await expect(page.locator('svg[onload]')).toHaveCount(0);
    await expect(page.locator('vite-error-overlay')).toHaveCount(0);
    expect(
      await page.evaluate(() => ({
        local: Object.keys(localStorage),
        session: Object.keys(sessionStorage),
      })),
    ).toEqual({ local: [], session: [] });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-22-xss-${info.project.name}.png`,
        ),
      });
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Mi perfil', exact: true })).toBeVisible();
    expect(dialogs).toEqual([]);
    expect(errors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});
