import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test } from '@playwright/test';
import { account, cleanup } from './local-auth';

test('user prepares, completes and restores a realtime text simulation', async ({
  page,
  request,
}, testInfo) => {
  test.setTimeout(90_000);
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
    await page.getByLabel('Nombre de la organización', { exact: true }).fill('Simulación E2E');
    await page
      .getByLabel('Identificador de la organización', { exact: true })
      .fill(`simulation-${randomBytes(8).toString('hex')}`);
    await page.getByRole('button', { name: 'Crear organización', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Simulación E2E', exact: true })).toBeVisible();

    await page.locator('.management-navigation summary:visible').click();
    await page.getByRole('link', { name: 'Escenarios', exact: true }).click();
    await page.getByRole('button', { name: 'Nuevo escenario' }).click();
    await page.getByLabel('Título', { exact: true }).fill('Llamada de descubrimiento');
    await page
      .getByLabel('Objetivo del escenario')
      .fill('Comprender la situación antes de pedir una reunión.');
    await page.getByRole('button', { name: 'Crear borrador' }).click();
    await expect(page.getByText('El borrador cumple las reglas de publicación.')).toBeVisible();
    await page.getByLabel('Empresa', { exact: true }).fill('Acme Industrial');
    await page.getByLabel('Prospecto', { exact: true }).fill('Marta Ruiz');
    await page.getByLabel('Cargo', { exact: true }).fill('Responsable de compras');
    await page.getByLabel('Sector', { exact: true }).fill('Logística');
    await page.getByRole('button', { name: 'Guardar' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Borrador guardado.' })).toBeVisible();
    await page.getByRole('button', { name: 'Publicar versión' }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Versión 1 publicada y sellada.' }),
    ).toBeVisible();

    await page.getByRole('link', { name: 'Entrenar', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Entrenar', exact: true })).toBeVisible();
    const notice = page.getByRole('button', { name: 'Cerrar aviso' });
    if (await notice.isVisible()) await notice.click();
    const search = page.getByRole('searchbox', { name: 'Buscar escenarios' });
    await search.fill('sin coincidencias');
    await expect(page.getByText('No hay escenarios que coincidan con tus filtros.')).toBeVisible();
    await page.getByRole('button', { name: 'Limpiar filtros' }).click();
    await page.getByRole('combobox', { name: 'Sector', exact: true }).selectOption('Logística');
    await search.fill('acme industrial');
    const practice = page.getByRole('link', {
      name: 'Preparar llamada: Llamada de descubrimiento',
    });
    await expect(practice).toBeVisible();
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR && testInfo.project.name === 'mobile') {
      await search.blur();
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `training-${testInfo.project.name}.png`,
        ),
      });
    }
    await practice.click();
    await expect(page.getByRole('heading', { name: 'Tu objetivo', exact: true })).toBeVisible();
    await expect(page.getByLabel('Tu hipótesis')).toBeVisible();
    await page
      .getByLabel('Tu hipótesis')
      .fill('La empresa puede tener un proceso manual que limita sus oportunidades.');
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.getByLabel('Tu hipótesis').blur();
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `${testInfo.project.name === 'mobile' ? 'briefing' : 'training'}-${testInfo.project.name}.png`,
        ),
      });
    }
    await page.getByRole('button', { name: 'Practicar por texto' }).click();

    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
    await expect(page.getByText('Modo de prueba · Respuestas simuladas')).toBeVisible();
    const opening = 'Hola 😀, ¿cómo gestionáis actualmente este proceso?';
    await page.getByLabel('Tu respuesta').fill(opening);
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.getByText(opening, { exact: true })).toBeVisible();
    await expect(page.locator('.transcript-turn.is-prospect')).toHaveCount(1);
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-9-${testInfo.project.name}.png`,
        ),
      });
    }

    await page.goBack();
    await expect(page.getByLabel('Tu hipótesis')).toBeVisible();
    await page.goForward();
    await expect(page.getByText(opening, { exact: true })).toBeVisible();
    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
    await page.getByRole('button', { name: 'Colgar' }).click();
    await expect(page.getByText('Práctica finalizada', { exact: true })).toBeVisible();
    await expect(page.getByText('El transcript completo ha quedado guardado.')).toBeVisible();
    await expect(page.getByText(opening, { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Ver informe', exact: true }).click();
    await expect(page).toHaveURL(/\/report\//);
    await expect(page).toHaveTitle('Pein · Informe de la llamada');
    await expect(
      page.getByRole('heading', { name: 'Llamada de descubrimiento', exact: true }),
    ).toBeVisible();
    await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible({
      timeout: 45_000,
    });
    await expect(
      page.getByText('Modo de prueba: sin evaluación semántica', { exact: true }),
    ).toBeVisible();
    await expect(page.locator('.report-turn')).toHaveCount(2);
    await expect(page.locator('vite-error-overlay')).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-13-${testInfo.project.name}.png`,
        ),
        fullPage: false,
      });
    }
    await page.getByLabel('Buscar en el transcript').fill('inexistente');
    await expect(page.getByText('No hay turnos que coincidan con tus filtros.')).toBeVisible();
    await page.getByLabel('Eventos', { exact: true }).selectOption('all');
    await page
      .getByRole('complementary', { name: 'Timeline de la llamada' })
      .getByRole('button', { name: 'Pregunta abierta', exact: true })
      .first()
      .click();
    await expect(page.getByLabel('Buscar en el transcript')).toHaveValue('');
    await expect(page.locator('.report-turn.is-selected')).toContainText(opening);
    await expect(page.locator('.report-turn.is-selected')).toBeFocused();
    await page.locator('.report-turn.is-selected .report-annotations button').first().click();
    await expect(page.locator('.report-turn.is-selected mark')).toHaveText(
      '¿cómo gestionáis actualmente este proceso?',
    );
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-13-transcript-${testInfo.project.name}.png`,
        ),
      });
    }
    await page.getByText('Ver valores y navegar a los turnos', { exact: true }).click();
    await page.getByRole('button', { name: 'Turno 2', exact: true }).focus();
    await page.keyboard.press('Enter');
    await expect(page.locator('.report-turn.is-selected')).toContainText('Turno 2');
    await page.getByRole('link', { name: 'Volver a la llamada' }).click();
    await expect(page.getByRole('link', { name: 'Ver informe' })).toBeVisible();
    await page.getByRole('link', { name: 'Ver informe' }).click();
    await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible();
    expect(browserErrors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});
