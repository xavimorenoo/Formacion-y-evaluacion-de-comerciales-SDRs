import { randomBytes } from 'node:crypto';
import { expect, test } from '@playwright/test';
import { account, cleanup } from './local-auth';

test('admin creates, edits, previews, publishes and archives a scenario', async ({
  page,
  request,
}) => {
  const person = await account(request);
  const browserErrors: string[] = [];
  page.on('pageerror', (error) => browserErrors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') browserErrors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible();
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await page.getByText('Crear una organización', { exact: true }).click();
    await page.getByLabel('Nombre de la organización', { exact: true }).fill('Builder E2E');
    await page
      .getByLabel('Identificador de la organización', { exact: true })
      .fill(`builder-${randomBytes(8).toString('hex')}`);
    await page.getByRole('button', { name: 'Crear organización', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Builder E2E', exact: true })).toBeVisible();

    await page.locator('.management-navigation summary:visible').click();
    await page.getByRole('link', { name: 'Escenarios', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Escenarios de práctica.' })).toBeVisible();
    await page.getByRole('button', { name: 'Nuevo escenario' }).click();
    await page.getByLabel('Título', { exact: true }).fill('Primera llamada industrial');
    await page
      .getByLabel('Objetivo del escenario')
      .fill('Descubrir una necesidad antes de presentar una solución.');
    await page.getByRole('button', { name: 'Crear borrador' }).click();

    await expect(page.getByRole('heading', { name: 'Primera llamada industrial' })).toBeVisible();
    await expect(page.getByText('El borrador cumple las reglas de publicación.')).toBeVisible();
    await page.getByLabel('Empresa', { exact: true }).fill('Acme Industrial');
    await page.getByLabel('Título interno').fill('Primera llamada industrial revisada');
    await page.getByRole('button', { name: 'Guardar' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Borrador guardado.' })).toBeVisible();

    await page.getByRole('button', { name: 'Publicar versión' }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Versión 1 publicada y sellada.' }),
    ).toBeVisible();
    await expect(page.getByText('Publicado', { exact: true })).toBeVisible();

    await page.getByRole('button', { name: 'Preview' }).click();
    await expect(page.getByText('Pre-call briefing')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Acme Industrial' })).toBeVisible();

    await page.getByRole('button', { name: 'Archivar' }).click();
    await expect(page.getByText('Archivado', { exact: true })).toBeVisible();
    await expect(
      page.getByRole('status').filter({ hasText: 'Escenario archivado.' }),
    ).toBeVisible();
    expect(browserErrors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});
