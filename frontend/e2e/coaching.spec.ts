import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import { account, cleanup } from './local-auth';

const pitch = 'Te ofrezco nuestra solución.';

async function startPractice(page: Page, person: { email: string; password: string }) {
  await page.goto('/login');
  await page.getByLabel('Correo electrónico').fill(person.email);
  await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
  await page.getByRole('button', { name: 'Entrar', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible();
  await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
  await page.getByText('Crear una organización', { exact: true }).click();
  await page.getByLabel('Nombre de la organización', { exact: true }).fill('Coach E2E');
  await page
    .getByLabel('Identificador de la organización', { exact: true })
    .fill(`coach-${randomBytes(8).toString('hex')}`);
  await page.getByRole('button', { name: 'Crear organización', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Coach E2E', exact: true })).toBeVisible();
  await page.locator('.management-navigation summary:visible').click();
  await page.getByRole('link', { name: 'Escenarios', exact: true }).click();
  await page.getByRole('button', { name: 'Nuevo escenario' }).click();
  await page.getByLabel('Título', { exact: true }).fill('Práctica con coach');
  await page.getByLabel('Objetivo del escenario').fill('Escuchar antes de presentar una solución.');
  await page.getByRole('button', { name: 'Crear borrador' }).click();
  await expect(page.getByText('El borrador cumple las reglas de publicación.')).toBeVisible();
  await page.getByRole('button', { name: 'Publicar versión' }).click();
  await expect(
    page.getByRole('status').filter({ hasText: 'Versión 1 publicada y sellada.' }),
  ).toBeVisible();
  await page.getByRole('link', { name: 'Entrenar', exact: true }).click();
  await page.getByRole('link', { name: /^Preparar llamada:/ }).click();
  await page.getByLabel('Tu hipótesis').fill('Hipótesis que debo contrastar.');
  await page.getByText('Detalles de la práctica', { exact: true }).click();
  await expect(page.getByLabel('Coach durante la llamada')).not.toBeChecked();
  await page.getByLabel('Coach durante la llamada').check();
  await page.getByRole('button', { name: 'Practicar por texto' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
}

async function sendPitch(page: Page, text = pitch) {
  await page.getByLabel('Tu respuesta').fill(text);
  await page.getByRole('button', { name: 'Enviar', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Un momento para pensar' })).toBeVisible();
  await expect(page.locator('.coach-panel blockquote')).toHaveText(text);
  await expect(page.getByLabel('Tu respuesta')).toHaveCount(0);
}

function observeErrors(page: Page) {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  return errors;
}

test('coach pauses, persists and rewinds into an editable new attempt', async ({
  page,
  request,
}, testInfo) => {
  test.setTimeout(90_000);
  const person = await account(request);
  const errors = observeErrors(page);
  try {
    await startPractice(page, person);
    await sendPitch(page);
    await expect(page).toHaveTitle('Pein · Llamada · Práctica con coach');
    const clock = await page.locator('.call-timer').textContent();
    // A timed assertion checks that the visible call clock stays frozen during reflection.
    await page.waitForTimeout(1300);
    await expect(page.locator('.call-timer')).toHaveText(clock ?? '');
    await expect(page.locator('vite-error-overlay')).toHaveCount(0);
    for (const button of await page.locator('.coach-actions button').all()) {
      await button.hover();
      const contrast = await button.evaluate((element) => {
        const style = getComputedStyle(element);
        function luminance(color: string) {
          const rgb = (color.match(/[\d.]+/g) ?? [])
            .slice(0, 3)
            .map(Number)
            .map((value) => {
              const channel = value / 255;
              return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
            });
          return 0.2126 * rgb[0]! + 0.7152 * rgb[1]! + 0.0722 * rgb[2]!;
        }
        const foreground = luminance(style.color);
        const background = luminance(style.backgroundColor);
        return (
          (Math.max(foreground, background) + 0.05) / (Math.min(foreground, background) + 0.05)
        );
      });
      expect(contrast).toBeGreaterThanOrEqual(4.5);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-11-coach-${testInfo.project.name}.png`,
        ),
      });
    }
    await page.goBack();
    await expect(page.getByLabel('Tu hipótesis')).toBeVisible();
    await page.goForward();
    await expect(page.getByRole('heading', { name: 'Un momento para pensar' })).toBeVisible();
    const response = page.waitForResponse(
      (value) => value.url().endsWith('/coach') && value.request().method() === 'POST',
    );
    await page.getByRole('button', { name: 'Reintentar desde el último turno' }).click();
    const rewound = (await (await response).json()) as { rewind_count: number; turns: unknown[] };
    expect(rewound.rewind_count).toBe(1);
    expect(rewound.turns).toEqual([]);
    await expect(page.getByLabel('Tu respuesta')).toHaveValue(pitch);
    await expect(page.locator('.transcript-turn')).toHaveCount(0);
    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
    await expect(page.getByRole('checkbox', { name: 'Coach', exact: true })).toBeChecked();
    const improved = 'Hola, ¿cómo gestionáis actualmente este proceso?';
    await page.getByLabel('Tu respuesta').fill(improved);
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.locator('.transcript-turn.is-prospect')).toHaveCount(1);
    await expect(page.getByText(improved, { exact: true })).toBeVisible();
    await expect(page.locator('.coach-panel')).toHaveCount(0);
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-11-retry-${testInfo.project.name}.png`,
        ),
      });
    }
    await page.getByRole('button', { name: 'Colgar' }).click();
    await expect(page.getByText('Práctica finalizada', { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Ver informe' }).click();
    await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.locator('.report-overall')).toContainText('Práctica asistida');
    await expect(
      page.getByText(/Los reintentos conservan 2 turnos y 1 intervenciones descartados/),
    ).toBeVisible();
    await expect(page.locator('.report-turn')).toHaveCount(2);
    await expect(page.locator('.report-turn').filter({ hasText: pitch })).toHaveCount(0);
    expect(errors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});

for (const action of ['Continuar con este intento', 'Desactivar coach y continuar']) {
  test(`coach ${action} preserves transcript and OFF suppresses interventions`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000);
    const person = await account(request);
    const errors = observeErrors(page);
    try {
      await startPractice(page, person);
      await sendPitch(page);
      await page.getByRole('button', { name: action, exact: true }).click();
      await expect(page.locator('.coach-panel')).toHaveCount(0);
      await expect(page.locator('.transcript-turn.is-sdr')).toHaveCount(1);
      await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
      const toggle = page.getByRole('checkbox', { name: 'Coach', exact: true });
      if (action === 'Continuar con este intento') {
        await expect(toggle).toBeChecked();
        const response = page.waitForResponse(
          (value) => value.url().endsWith('/coach') && value.request().method() === 'POST',
        );
        await toggle.uncheck();
        expect((await response).status()).toBe(200);
      }
      await expect(toggle).not.toBeChecked();
      await page.getByLabel('Tu respuesta').fill(pitch);
      await page.getByRole('button', { name: 'Enviar', exact: true }).click();
      await expect(page.locator('.transcript-turn.is-prospect')).toHaveCount(2);
      await expect(page.locator('.coach-panel')).toHaveCount(0);
      await expect(page.locator('vite-error-overlay')).toHaveCount(0);
      expect(errors).toEqual([]);
    } finally {
      cleanup(person.id);
    }
  });
}

test('a natural unverified assertion receives safe coaching without internal tags', async ({
  page,
  request,
}, testInfo) => {
  test.setTimeout(90_000);
  const person = await account(request);
  const errors = observeErrors(page);
  try {
    await startPractice(page, person);
    await sendPitch(page, 'Te confirmo que tenéis una necesidad pendiente.');
    await expect(
      page.getByText(
        'Has dado por confirmada información que aún no has contrastado con el prospecto.',
      ),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Desactivar coach y continuar' }).click();
    await expect(page.locator('.coach-panel')).toHaveCount(0);
    for (let turn = 1; turn <= 3 && (await page.getByLabel('Tu respuesta').count()); turn++) {
      await page.getByLabel('Tu respuesta').fill(pitch);
      await page.getByRole('button', { name: 'Enviar', exact: true }).click();
      await expect(page.locator('.transcript-turn.is-prospect')).toHaveCount(turn + 1);
    }
    if (await page.getByRole('button', { name: 'Colgar' }).count()) {
      await page.getByRole('button', { name: 'Colgar' }).click();
    }
    await expect(page.getByRole('link', { name: 'Ver informe' })).toBeVisible();
    await page.getByRole('link', { name: 'Ver informe' }).click();
    await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByRole('heading', { name: 'Punto de no retorno' })).toBeVisible();
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.locator('.report-loss').scrollIntoViewIfNeeded();
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-13-loss-${testInfo.project.name}.png`,
        ),
      });
    }
    await page.getByRole('button', { name: 'Ver turno de pérdida' }).click();
    await expect(page.locator('.report-turn.is-selected')).toBeFocused();
    await expect(page.locator('.report-turn.is-selected')).toContainText(pitch);
    await page.getByRole('button', { name: 'Ver turno del coach' }).click();
    await expect(page.locator('.report-turn.is-selected')).toContainText('Turno 1');
    expect(errors).toEqual([]);
  } finally {
    cleanup(person.id);
  }
});
