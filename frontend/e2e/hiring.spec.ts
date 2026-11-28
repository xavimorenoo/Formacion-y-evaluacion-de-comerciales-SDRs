import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import type { components } from '../src/shared/api/schema';
import { account, cleanup, localAuth } from './local-auth';

async function loginApi(request: APIRequestContext, person: { email: string; password: string }) {
  const auth = localAuth();
  const response = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
    headers: auth.headers,
    data: person,
  });
  expect(response.status()).toBe(200);
  const { access_token: token } = (await response.json()) as { access_token: string };
  const headers = { Authorization: `Bearer ${token}` };
  expect((await request.get('http://127.0.0.1:8000/v1/me', { headers })).status()).toBe(200);
  return headers;
}
async function login(page: Page, person: { email: string; password: string }, url = '/login') {
  await page.goto(url);
  await page.getByLabel('Correo electrónico').fill(person.email);
  await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
  await page.getByRole('button', { name: 'Entrar', exact: true }).click();
}
test('manager invites, candidate completes an isolated battery, manager compares and revokes', async ({
  page,
  request,
}, info) => {
  test.setTimeout(240_000);
  const owner = await account(request),
    ana = await account(request),
    luis = await account(request);
  const errors: string[] = [],
    reportWrites: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('dialog', (dialog) => void dialog.accept());
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('request', (req) => {
    if (
      /\/(candidate|hiring)-report\//.test(page.url()) &&
      req.method() !== 'GET' &&
      req.url().includes('/v1/organizations/')
    )
      reportWrites.push(req.url());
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
          `checkpoint-16-${name}-${info.project.name}.png`,
        ),
      });
  }
  try {
    const admin = await loginApi(request, owner),
      candidate = await loginApi(request, luis);
    const created = await request.post('http://127.0.0.1:8000/v1/organizations', {
      headers: admin,
      data: { name: 'Selección comercial', slug: `hiring-${randomBytes(8).toString('hex')}` },
    });
    expect(created.status()).toBe(201);
    const org = (await created.json()) as { id: string },
      base = `http://127.0.0.1:8000/v1/organizations/${org.id}`;
    const versions: string[] = [];
    for (const title of ['Discovery industrial', 'Discovery de servicios']) {
      const response = await request.post(`${base}/scenarios`, {
        headers: admin,
        data: { title, description: 'Comprender la situación y su impacto.' },
      });
      expect(response.status()).toBe(201);
      const draft = (await response.json()) as components['schemas']['ScenarioBuilderResponse'];
      const published = await request.post(`${base}/scenarios/${draft.id}/publish`, {
        headers: admin,
        data: { revision: draft.draft.revision },
      });
      expect(published.status()).toBe(201);
      versions.push(((await published.json()) as { id: string }).id);
    }
    await login(page, owner);
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await page.getByRole('link', { name: 'Selección de candidatos →' }).click();
    await expect(page).toHaveTitle('Pein · Selección');
    await page.getByLabel('Nombre del candidato', { exact: true }).fill('Ana candidata');
    await page.getByLabel('Correo del candidato', { exact: true }).fill(ana.email);
    const expires = new Date(Date.now() + 7 * 86400_000);
    await page.getByLabel('Caducidad (hora local)').fill(expires.toISOString().slice(0, 16));
    await page.getByLabel('Resultados para el candidato').selectOption('AFTER_COMPLETION');
    await page.getByRole('checkbox', { name: /Discovery industrial/ }).check();
    await page.getByRole('checkbox', { name: /Discovery de servicios/ }).check();
    await page.getByRole('button', { name: 'Crear invitación', exact: true }).click();
    const link = page.getByLabel('Enlace de invitación');
    await expect(link).toBeVisible();
    const invitationUrl = await link.inputValue();
    await page.getByRole('button', { name: 'Ocultar enlace' }).click();
    await page.evaluate(() => window.scrollTo(0, 0));
    await snapshot('manager');
    await login(page, ana, invitationUrl);
    await expect(page.getByRole('button', { name: 'Aceptar invitación' })).toBeVisible();
    expect(new URL(page.url()).hash).toBe('');
    await page.getByRole('button', { name: 'Aceptar invitación' }).click();
    await expect(page).toHaveURL(/\/candidate$/);
    await expect(page).toHaveTitle('Pein · Mis pruebas');
    await expect(page.getByRole('heading', { name: 'Ana candidata', exact: true })).toBeVisible();
    await snapshot('candidate');
    for (const position of [1, 2]) {
      await page
        .getByLabel('Hipótesis de pain')
        .first()
        .fill('Un proceso manual puede limitar las oportunidades comerciales.');
      await page.getByRole('button', { name: `Iniciar prueba ${position}`, exact: true }).click();
      await expect(page).toHaveURL(/\/candidate-call\//);
      await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
      await expect(page.getByRole('checkbox', { name: /Coach/ })).toHaveCount(0);
      if (position === 1) {
        await page.getByLabel('Tu respuesta').fill('¿Cómo gestionáis actualmente este proceso?');
        await page.getByRole('button', { name: 'Enviar', exact: true }).click();
        await expect(page.locator('.transcript-turn.is-prospect')).toHaveCount(1);
        await snapshot('call');
      }
      await page.getByRole('button', { name: 'Finalizar llamada' }).click();
      await expect(page.getByText('Práctica finalizada', { exact: true })).toBeVisible();
      await page.getByRole('link', { name: 'Volver a mis pruebas', exact: true }).click();
      if (position === 1)
        await expect(page.getByRole('link', { name: /Ver informe de la prueba/ })).toHaveCount(0);
    }
    await expect(page.getByRole('link', { name: /Ver informe de la prueba/ })).toHaveCount(2);
    await page.getByRole('link', { name: 'Ver informe de la prueba 1', exact: true }).click();
    await expect(page.getByText('Evaluación aún no solicitada', { exact: true })).toBeVisible();
    await expect(page).toHaveTitle('Pein · Informe de la llamada');
    await page.getByRole('link', { name: 'Volver a mis pruebas', exact: true }).click();
    const invitation = await request.post(`${base}/hiring`, {
      headers: admin,
      data: {
        candidate_name: 'Luis candidato',
        email: luis.email,
        scenario_version_ids: versions,
        expires_at: expires.toISOString(),
        results_policy: 'WITHHELD',
      },
    });
    expect(invitation.status()).toBe(201);
    const invite = (await invitation.json()) as components['schemas']['InvitationCreated'];
    const accepted = await request.post('http://127.0.0.1:8000/v1/hiring/accept', {
      headers: candidate,
      data: { token: invite.token },
    });
    expect(accepted.status()).toBe(200);
    const battery = (await accepted.json()) as components['schemas']['AssessmentView'];
    for (const slot of battery.slots) {
      const start = await request.post(`${base}/hiring/${battery.id}/slots/${slot.id}/start`, {
        headers: candidate,
        data: { pain_hypothesis: 'Proceso manual' },
      });
      expect(start.status()).toBe(201);
      const call = (await start.json()) as { simulation_id: string };
      expect(
        (
          await request.post(`${base}/simulations/${call.simulation_id}/end`, {
            headers: candidate,
            data: { expected_revision: 1 },
          })
        ).status(),
      ).toBe(200);
    }
    await login(page, owner);
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await page.getByRole('link', { name: 'Selección de candidatos →' }).click();
    for (const name of ['Ana candidata', 'Luis candidato']) {
      const card = page
        .locator('article.hiring-slot')
        .filter({ has: page.getByRole('heading', { name, exact: true }) });
      await card.getByRole('button', { name: 'Evaluar pruebas finalizadas' }).click();
      await expect(card.getByText(/Evaluaciones solicitadas: 2/)).toBeVisible();
    }
    const roster = await request.get(`${base}/hiring`, { headers: admin });
    const assessments = (await roster.json()) as components['schemas']['AssessmentView'][];
    for (const item of assessments)
      for (const slot of item.slots) {
        await expect
          .poll(
            async () => {
              const report = await request.get(
                `${base}/hiring/${item.id}/reports/${slot.simulation_id}`,
                { headers: admin },
              );
              const body = (await report.json()) as { evaluation: { status: string } | null };
              return body.evaluation?.status;
            },
            { timeout: 45_000 },
          )
          .toBe('COMPLETED');
      }
    await page.getByRole('checkbox', { name: 'Comparar Ana candidata' }).check();
    await page.getByRole('checkbox', { name: 'Comparar Luis candidato' }).check();
    await page.getByRole('button', { name: 'Comparar selección' }).click();
    await expect(page.locator('.hiring-comparison table').first()).toBeVisible();
    await expect(page.locator('.hiring-comparison')).toContainText('Ana candidata');
    await expect(page.locator('.hiring-comparison')).toContainText('Luis candidato');
    await page.locator('.hiring-comparison').evaluate((element) => {
      window.scrollTo(0, window.scrollY + element.getBoundingClientRect().top - 100);
    });
    await snapshot('comparison');
    await page.getByRole('link', { name: 'Ver informe de Ana candidata, prueba 1' }).click();
    await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible();
    await snapshot('report');
    await page.getByRole('link', { name: 'Volver a selección', exact: true }).click();
    const luisCard = page
      .locator('article.hiring-slot')
      .filter({ has: page.getByRole('heading', { name: 'Luis candidato', exact: true }) });
    await luisCard.getByRole('button', { name: 'Revocar invitación' }).click();
    await luisCard.getByRole('button', { name: 'Conservar invitación' }).click();
    await expect(luisCard.getByText('¿Revocar el acceso del candidato?')).toHaveCount(0);
    await luisCard.getByRole('button', { name: 'Revocar invitación' }).click();
    await luisCard.getByRole('button', { name: 'Confirmar revocación' }).click();
    await expect(luisCard).toContainText('Revocada');
    expect(reportWrites).toEqual([]);
    expect(errors).toEqual([]);
  } finally {
    cleanup(owner.id);
    cleanup(ana.id);
    cleanup(luis.id);
  }
});
