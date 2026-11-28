import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test, type APIRequestContext, type Page, type TestInfo } from '@playwright/test';
import { account, cleanup, localAuth } from './local-auth';

async function login(page: Page, person: { email: string; password: string }) {
  await page.goto('/login');
  await page.getByLabel('Correo electrónico').fill(person.email);
  await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
  await page.getByRole('button', { name: 'Entrar', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible({ timeout: 15_000 });
}

async function fixture(request: APIRequestContext) {
  const person = await account(request);
  const auth = localAuth();
  const response = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
    headers: auth.headers,
    data: { email: person.email, password: person.password },
  });
  const headers = { Authorization: `Bearer ${(await response.json()).access_token}` };
  const api = 'http://127.0.0.1:8000/v1';
  const organization = await request.post(`${api}/organizations`, {
    headers,
    data: { name: 'Equipo que aprende', slug: `learning-${randomBytes(8).toString('hex')}` },
  });
  expect(organization.status()).toBe(201);
  const org = (await organization.json()).id as string;
  const draft = await request.post(`${api}/organizations/${org}/scenarios`, {
    headers,
    data: {
      title: 'Descubrimiento compartido',
      description: 'Escuchar el proceso antes de proponer.',
    },
  });
  expect(draft.status()).toBe(201);
  const scenario = (await draft.json()).id;
  expect(
    (
      await request.post(`${api}/organizations/${org}/scenarios/${scenario}/publish`, {
        headers,
        data: { revision: 1 },
      })
    ).status(),
  ).toBe(201);
  return { person, headers, api, org };
}

async function finishAndShare(page: Page, person: { email: string; password: string }) {
  await login(page, person);
  await page.locator('#main-content').getByRole('link', { name: 'Entrenar', exact: true }).click();
  await page.getByRole('link', { name: 'Preparar llamada', exact: true }).click();
  await page
    .getByLabel('¿Cuál es tu hipótesis de dolor?')
    .fill('Un proceso manual genera demoras.');
  await page.getByRole('button', { name: 'Iniciar llamada', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible({
    timeout: 15_000,
  });
  await page.getByLabel('Tu respuesta').fill('¿Cómo gestionáis actualmente este proceso?');
  await page.getByRole('button', { name: 'Enviar', exact: true }).click();
  await expect(page.locator('.transcript-turn')).toHaveCount(2, { timeout: 25_000 });
  await page.getByRole('button', { name: 'Finalizar llamada', exact: true }).click();
  await page.getByRole('link', { name: 'Ver informe', exact: true }).click();
  await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible({
    timeout: 45_000,
  });
  const share = page.getByRole('region', { name: 'Compartir replay' });
  await expect(share.getByRole('button', { name: 'Publicar replay interno' })).toBeDisabled();
  await share.getByRole('checkbox').check();
  await share.getByRole('button', { name: 'Publicar replay interno' }).click();
  await share.getByRole('link', { name: 'Abrir replay compartido' }).click();
  await expect(page).toHaveURL(/\/replay\//);
  await expect(page).toHaveTitle('Pein · Replay compartido');
  await expect(page.getByRole('heading', { name: 'Transcript anotado' })).toBeVisible();
  return new URL(page.url()).pathname.split('/').at(-1)!;
}

async function snapshot(page: Page, info: TestInfo, name: string) {
  const notice = page.getByRole('button', { name: 'Cerrar aviso' });
  if (await notice.isVisible()) await notice.click();
  await expect(page.locator('vite-error-overlay')).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
    await page.screenshot({
      path: path.join(
        process.env.PEIN_E2E_SCREENSHOTS_DIR,
        `checkpoint-19-${name}-${info.project.name}.png`,
      ),
    });
}

test('manager shares a readonly replay, publishes a moment, filters and revokes access', async ({
  page,
  request,
}, info) => {
  test.setTimeout(150_000);
  const f = await fixture(request);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    const replay = await finishAndShare(page, f.person);
    const sharedUrl = page.url();
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Bienvenido a Pein.' })).toBeVisible();
    await page.getByLabel('Correo electrónico').fill(f.person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(f.person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page).toHaveURL(sharedUrl);
    await expect(page.getByRole('heading', { name: 'Transcript anotado' })).toBeVisible();
    await page.getByRole('heading', { name: 'Transcript anotado' }).scrollIntoViewIfNeeded();
    await snapshot(page, info, 'replay');
    await page
      .getByRole('button', { name: /Marcar buen momento/ })
      .first()
      .click();
    const form = page.getByRole('region', { name: 'Crear momento' });
    await form.getByLabel('Título del momento').fill('Pregunta abierta sobre el proceso');
    await form
      .getByLabel('Por qué es un buen momento')
      .fill('Invita a describir la situación antes de presentar una solución.');
    await form.getByLabel('Capa SPIN').selectOption('SITUATION');
    await snapshot(page, info, 'curation');
    await form.getByRole('button', { name: 'Guardar y publicar momento' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Momento publicado' })).toBeVisible();
    await page.getByRole('link', { name: 'Volver a la biblioteca' }).click();
    await expect(page).toHaveTitle('Pein · Biblioteca del equipo');
    await expect(
      page.getByRole('heading', { name: 'Pregunta abierta sobre el proceso' }),
    ).toBeVisible();
    await page.getByRole('combobox', { name: 'SPIN', exact: true }).selectOption('IMPLICATION');
    await page.getByRole('button', { name: 'Aplicar filtros' }).click();
    await expect(
      page.getByRole('heading', { name: 'Todavía no hay contenido para estos filtros' }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Limpiar filtros' }).click();
    await expect(
      page.getByRole('heading', { name: 'Pregunta abierta sobre el proceso' }),
    ).toBeVisible();
    for (const label of ['Industria', 'Persona', 'Producto'])
      await page.getByRole('combobox', { name: label, exact: true }).selectOption({ index: 1 });
    await page.getByRole('combobox', { name: 'SPIN', exact: true }).selectOption('SITUATION');
    await page.getByRole('button', { name: 'Aplicar filtros' }).click();
    await expect(page.getByRole('link', { name: 'Ver turno en contexto' })).toBeVisible();
    await page.locator('.learning-card').first().scrollIntoViewIfNeeded();
    await snapshot(page, info, 'library');
    await page.getByRole('link', { name: 'Ver turno en contexto' }).click();
    await expect(page).toHaveURL(/\?turn=/);
    await expect(page.locator('.report-turn.is-selected')).toHaveCount(1);
    await snapshot(page, info, 'context');
    await page.getByRole('button', { name: 'Retirar replay', exact: true }).click();
    await expect(page).toHaveURL(/\/app\/learning$/);
    await expect(
      page.getByRole('heading', { name: 'Todavía no hay contenido para estos filtros' }),
    ).toBeVisible();
    expect(
      (
        await request.get(`${f.api}/organizations/${f.org}/learning/replays/${replay}`, {
          headers: f.headers,
        })
      ).status(),
    ).toBe(404);
    await page
      .getByRole('heading', { name: 'Todavía no hay contenido para estos filtros' })
      .scrollIntoViewIfNeeded();
    await snapshot(page, info, 'withdrawn');
    expect(errors).toEqual([]);
  } finally {
    cleanup(f.person.id);
  }
});

test('coach proposes a moment and a manager explicitly confirms it', async ({
  page,
  request,
}, info) => {
  test.setTimeout(180_000);
  const f = await fixture(request);
  const coach = await account(request);
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    const auth = localAuth();
    const authResponse = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
      headers: auth.headers,
      data: { email: coach.email, password: coach.password },
    });
    const coachHeaders = { Authorization: `Bearer ${(await authResponse.json()).access_token}` };
    const profile = await request.get(`${f.api}/me`, { headers: coachHeaders });
    const added = await request.post(`${f.api}/organizations/${f.org}/members`, {
      headers: f.headers,
      data: { user_id: (await profile.json()).id, roles: ['Coach'] },
    });
    expect(added.status()).toBe(201);
    const sharedId = await finishAndShare(page, f.person);
    // Reload starts a fresh memory-only session, then sign in as the coach.
    await login(page, coach);
    await page
      .locator('#main-content')
      .getByRole('link', { name: 'Entrenar', exact: true })
      .click();
    await page.getByRole('link', { name: 'Biblioteca del equipo', exact: true }).click();
    await page.getByRole('button', { name: 'Replays compartidos', exact: true }).click();
    await page.getByRole('link', { name: 'Ver replay', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Retirar replay', exact: true })).toHaveCount(0);
    await page
      .getByRole('button', { name: /Marcar buen momento/ })
      .first()
      .click();
    const form = page.getByRole('region', { name: 'Crear momento' });
    await form.getByLabel('Título del momento').fill('Propuesta del formador');
    await form
      .getByLabel('Por qué es un buen momento')
      .fill('Explora la situación sin precipitar el pitch.');
    await form.getByRole('button', { name: 'Enviar propuesta' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Propuesta enviada' })).toBeVisible();
    await login(page, f.person);
    await page
      .locator('#main-content')
      .getByRole('link', { name: 'Entrenar', exact: true })
      .click();
    await page.getByRole('link', { name: 'Biblioteca del equipo', exact: true }).click();
    await page.getByRole('button', { name: 'Propuestas por revisar' }).click();
    await expect(page.getByRole('heading', { name: 'Propuesta del formador' })).toBeVisible();
    await page.locator('.learning-card').first().scrollIntoViewIfNeeded();
    await snapshot(page, info, 'proposal');
    await page.getByRole('button', { name: 'Confirmar momento' }).click();
    await expect(page.getByRole('heading', { name: 'No hay propuestas pendientes' })).toBeVisible();
    await page.getByRole('button', { name: 'Buenos momentos', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Propuesta del formador' })).toBeVisible();
    await page.getByRole('link', { name: 'Ver turno en contexto' }).click();
    expect(
      (
        await request.post(`${f.api}/organizations/${f.org}/learning/replays/${sharedId}/revoke`, {
          headers: f.headers,
        })
      ).status(),
    ).toBe(200);
    await expect(
      page.getByRole('heading', { name: 'Replay no disponible', exact: true }),
    ).toBeVisible({ timeout: 20_000 });
    await snapshot(page, info, 'revoked-open');
  } finally {
    cleanup(f.person.id);
    cleanup(coach.id);
  }
});
