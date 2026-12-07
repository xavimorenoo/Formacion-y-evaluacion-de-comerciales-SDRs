import path from 'node:path';
import { randomBytes } from 'node:crypto';
import { expect, test } from '@playwright/test';
import { account, cleanup, localAuth } from './local-auth';

test('manager generates a private draft, reviews and edits it, then explicitly publishes', async ({
  page,
  request,
}, info) => {
  const person = await account(request);
  const errors: string[] = [];
  const publications: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  page.on('request', (req) => {
    if (req.method() === 'POST' && req.url().endsWith('/publish')) publications.push(req.url());
  });
  async function snapshot(name: string) {
    const notice = page.getByRole('button', { name: 'Cerrar aviso' });
    if (await notice.isVisible()) await notice.click();
    await expect(page.locator('vite-error-overlay')).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-17-${name}-${info.project.name}.png`,
        ),
      });
  }
  try {
    const auth = localAuth();
    const login = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
      headers: auth.headers,
      data: { email: person.email, password: person.password },
    });
    const { access_token: token } = (await login.json()) as { access_token: string };
    const headers = { Authorization: `Bearer ${token}` };
    const response = await request.post('http://127.0.0.1:8000/v1/organizations', {
      headers,
      data: {
        name: 'Laboratorio de escenarios',
        slug: `generator-${randomBytes(8).toString('hex')}`,
      },
    });
    expect(response.status()).toBe(201);
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible();
    await page.locator('.management-navigation summary:visible').click();
    await page.getByRole('link', { name: 'Escenarios', exact: true }).click();
    await page.getByRole('link', { name: 'Generar con IA' }).click();
    await expect(page).toHaveURL(/\/scenarios\/generate$/);
    await expect(page).toHaveTitle('Pein · Generar escenario');
    await page
      .getByLabel('Situación comercial')
      .fill(
        'Un equipo vende software de planificación a empresas industriales. Practicar situación, problemas e impacto antes de ofrecer una reunión.',
      );
    await page.getByLabel('Dificultad del escenario').selectOption('HARD');
    await snapshot('generator');
    await page.getByRole('button', { name: 'Generar borrador', exact: true }).click();
    await expect(
      page.getByRole('heading', { name: 'Descubrimiento de procesos comerciales', exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText('Modo de prueba · Ejemplo ficticio', { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Publicar versión', exact: true }),
    ).toBeDisabled();
    await expect(page.getByText('Borrador', { exact: true })).toBeVisible();
    expect(publications).toEqual([]);
    await snapshot('review');
    const confirmation = page.getByRole('checkbox', { name: /He revisado la coherencia/ });
    await confirmation.check();
    await expect(page.getByRole('button', { name: 'Publicar versión' })).toBeEnabled();
    await page.getByLabel('Título interno').fill('Discovery industrial revisado');
    await expect(confirmation).not.toBeChecked();
    await expect(page.getByRole('button', { name: 'Publicar versión' })).toBeDisabled();
    await page.getByRole('button', { name: 'Guardar', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Borrador guardado.' })).toBeVisible();
    await page.getByRole('button', { name: 'Facts y SPIN', exact: true }).click();
    await expect(page.getByText('4 facts', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Grafo y dificultad', exact: true }).click();
    await expect(page.getByText('Dependencias entre facts', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Preview', exact: true }).click();
    await expect(page.getByText('Pre-call briefing', { exact: true })).toBeVisible();
    await confirmation.check();
    await page.getByRole('button', { name: 'Publicar versión', exact: true }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Versión 1 publicada y sellada.' }),
    ).toBeVisible();
    expect(publications).toHaveLength(1);
    await expect(page.getByText('Publicado', { exact: true })).toBeVisible();
    await snapshot('published');
    expect(errors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});
