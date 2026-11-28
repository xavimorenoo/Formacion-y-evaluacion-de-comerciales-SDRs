import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test, type APIRequestContext } from '@playwright/test';
import type { components } from '../src/shared/api/schema';
import { account, cleanup, localAuth } from './local-auth';

async function loginApi(
  request: APIRequestContext,
  person: { email: string; password: string },
  name: string,
) {
  const auth = localAuth();
  const response = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
    headers: auth.headers,
    data: { email: person.email, password: person.password },
  });
  expect(response.status()).toBe(200);
  const { access_token: token } = (await response.json()) as { access_token: string };
  const headers = { Authorization: `Bearer ${token}` };
  const profile = await request.patch('http://127.0.0.1:8000/v1/me', {
    headers,
    data: { display_name: name },
  });
  expect(profile.status()).toBe(200);
  return { headers, profile: (await profile.json()) as { id: string } };
}

test('manager reads compatible team data and reports and manages pinned assignments', async ({
  page,
  request,
}, info) => {
  test.setTimeout(180_000);
  const owner = await account(request),
    manager = await account(request);
  const ana = await account(request),
    luis = await account(request);
  const errors: string[] = [];
  const reportWrites: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.on('request', (request) => {
    if (
      page.url().includes('/team-report/') &&
      request.method() !== 'GET' &&
      request.url().includes('/simulations/')
    )
      reportWrites.push(request.url());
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
          `checkpoint-15-${name}-${info.project.name}.png`,
        ),
      });
  }
  try {
    const admin = await loginApi(request, owner, 'Admin QA');
    const lead = await loginApi(request, manager, 'Manager QA');
    const first = await loginApi(request, ana, 'Ana SDR');
    const second = await loginApi(request, luis, 'Luis SDR');
    const created = await request.post('http://127.0.0.1:8000/v1/organizations', {
      headers: admin.headers,
      data: { name: 'Equipo manager', slug: `manager-${randomBytes(8).toString('hex')}` },
    });
    expect(created.status()).toBe(201);
    const org = (await created.json()) as { id: string };
    const base = `http://127.0.0.1:8000/v1/organizations/${org.id}`;
    const members: string[] = [];
    for (const [person, role] of [
      [lead, 'SalesManager'],
      [first, 'SDR'],
      [second, 'SDR'],
    ] as const) {
      const added = await request.post(`${base}/members`, {
        headers: admin.headers,
        data: { user_id: person.profile.id, roles: [role] },
      });
      expect(added.status()).toBe(201);
      members.push(((await added.json()) as { id: string }).id);
    }
    const draftResponse = await request.post(`${base}/scenarios`, {
      headers: admin.headers,
      data: {
        title: 'Discovery del equipo',
        description: 'Comprender la situación y el problema.',
      },
    });
    expect(draftResponse.status()).toBe(201);
    const draft = (await draftResponse.json()) as components['schemas']['ScenarioBuilderResponse'];
    const published = await request.post(`${base}/scenarios/${draft.id}/publish`, {
      headers: admin.headers,
      data: { revision: draft.draft.revision },
    });
    expect(published.status()).toBe(201);
    const version = (await published.json()) as { id: string };
    expect(
      (
        await request.post(`${base}/scenarios/${draft.id}/publish`, {
          headers: admin.headers,
          data: { revision: draft.draft.revision },
        })
      ).status(),
    ).toBe(201);
    async function practice(
      headers: { Authorization: string },
      assisted = false,
      evaluation = true,
    ) {
      const response = await request.post(`${base}/simulations`, {
        headers,
        data: {
          scenario_version_id: version.id,
          pain_hypothesis: 'Hipótesis de QA',
          coach_mode: assisted ? 'ON' : 'OFF',
        },
      });
      expect(response.status()).toBe(201);
      const call = (await response.json()) as { id: string; revision: number };
      expect(
        (
          await request.post(`${base}/simulations/${call.id}/end`, {
            headers,
            data: { expected_revision: call.revision },
          })
        ).status(),
      ).toBe(200);
      if (evaluation) {
        expect(
          (await request.post(`${base}/simulations/${call.id}/evaluation`, { headers })).status(),
        ).toBe(202);
        await expect
          .poll(
            async () =>
              (
                (await (
                  await request.get(`${base}/simulations/${call.id}/evaluation`, { headers })
                ).json()) as { status: string }
              ).status,
            { timeout: 45_000 },
          )
          .toBe('COMPLETED');
      }
      return call.id;
    }
    await practice(first.headers);
    await practice(second.headers);
    await practice(first.headers, true);
    const noJob = await practice(first.headers, false, false);
    const active = await request.post(`${base}/simulations`, {
      headers: first.headers,
      data: { scenario_version_id: version.id, pain_hypothesis: 'En curso' },
    });
    expect(active.status()).toBe(201);

    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(manager.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(manager.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page).toHaveURL(/\/app$/, { timeout: 15_000 });
    // Cuenta provides the same team entry on desktop and mobile.
    await page.getByRole('link', { name: 'Cuenta', exact: true }).click();
    await page.getByRole('link', { name: /Ver equipo/ }).click();
    await expect(page).toHaveURL(/\/app\/team$/);
    await expect(page).toHaveTitle('Pein · Equipo');
    await expect(page.getByRole('heading', { name: 'Tu equipo, en práctica.' })).toBeVisible();
    await expect(page.locator('.team-roster li')).toHaveCount(2);
    await expect(page.getByText('SDRs seleccionados', { exact: true })).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 0));
    await snapshot('team');
    const spin = page.getByRole('region', { name: 'SPIN de tu equipo' });
    await expect(spin.getByText('Sin asistencia', { exact: false })).toBeVisible();
    await expect(spin.getByText('Práctica asistida', { exact: false })).toBeVisible();
    const comparison = page.getByRole('region', { name: 'Comparaciones compatibles' });
    await expect(comparison.getByRole('link', { name: 'Ana SDR' })).toBeVisible();
    await expect(comparison.getByRole('link', { name: 'Luis SDR' })).toBeVisible();
    await spin.evaluate((element) => element.scrollIntoView({ block: 'start' }));
    await snapshot('spin');
    await page.getByRole('combobox', { name: 'SDR para asignar' }).selectOption(members[1]!);
    await page.getByRole('combobox', { name: 'Versión para asignar' }).selectOption(version.id);
    await page.getByRole('button', { name: 'Asignar práctica' }).click();
    await expect(page.getByText('Asignación guardada.')).toBeVisible();
    const own = await request.get(`${base}/analytics/me`, { headers: first.headers });
    expect(
      ((await own.json()) as components['schemas']['SdrDashboard']).assignments[0]!
        .scenario_version_id,
    ).toBe(version.id);
    await practice(first.headers, false, false);
    await page.getByRole('button', { name: 'Actualizar equipo' }).click();
    await expect(
      page.getByText('Completada · 1 llamadas completadas', { exact: true }),
    ).toBeVisible();
    await page.getByRole('combobox', { name: 'SDR para asignar' }).selectOption(members[2]!);
    await page.getByRole('button', { name: 'Asignar práctica' }).click();
    await expect(page.locator('.team-assignment-list li')).toHaveCount(2);
    const luisAssignment = page.locator('.team-assignment-list li').filter({ hasText: 'Luis SDR' });
    await luisAssignment.getByRole('button', { name: 'Cancelar asignación' }).click();
    await luisAssignment.getByRole('button', { name: 'Conservar' }).click();
    await luisAssignment.getByRole('button', { name: 'Cancelar asignación' }).click();
    await luisAssignment.getByRole('button', { name: 'Confirmar cancelación' }).click();
    await expect(luisAssignment.getByText('Cancelada · 0 llamadas completadas')).toBeVisible();
    await page
      .getByRole('heading', { name: 'Asignaciones de práctica' })
      .evaluate((element) => element.scrollIntoView({ block: 'start' }));
    await snapshot('assignments');
    await page.getByLabel('Nombre del SDR').fill('Ana');
    await page.getByRole('combobox', { name: 'Práctica', exact: true }).selectOption('ASSISTED');
    await page.getByRole('button', { name: 'Aplicar filtros' }).click();
    await expect(page.locator('.team-roster li')).toHaveCount(1);
    await expect(comparison.getByRole('link')).toHaveCount(0);
    await page.getByRole('button', { name: 'Restablecer' }).click();
    await expect(page.locator('.team-roster li')).toHaveCount(2);
    await page
      .locator('.team-roster li')
      .filter({ hasText: 'Ana SDR' })
      .getByRole('link', { name: /Ver detalle/ })
      .click();
    await expect(page).toHaveTitle('Pein · Detalle del SDR');
    await expect(page.getByRole('heading', { name: 'Práctica de Ana SDR' })).toBeVisible();
    await expect(page.getByRole('link', { name: /Retomar llamada/ })).toHaveCount(0);
    await expect(page.getByText('Informe disponible al finalizar')).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 0));
    await snapshot('detail');
    await page.locator(`a[href="/team-report/${org.id}/${members[1]}/${noJob}"]`).click();
    await expect(page).toHaveTitle('Pein · Informe de la llamada');
    await expect(page.getByRole('heading', { name: 'Evaluación aún no solicitada' })).toBeVisible();
    await expect(page.getByText('Informe post-call · Versión 1 · Solo lectura')).toBeVisible();
    await expect(page.getByRole('link', { name: /Volver a la llamada/ })).toHaveCount(0);
    await snapshot('report');
    expect(reportWrites).toEqual([]);
    expect(errors).toEqual([]);
  } finally {
    cleanup(owner.id);
    cleanup(manager.id);
    cleanup(ana.id);
    cleanup(luis.id);
  }
});
