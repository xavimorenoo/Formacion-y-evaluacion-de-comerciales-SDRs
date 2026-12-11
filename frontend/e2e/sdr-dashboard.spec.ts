import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type APIRequestContext } from '@playwright/test';
import type { components } from '../src/shared/api/schema';
import { account, cleanup, localAuth } from './local-auth';

const root = fileURLToPath(new URL('../../', import.meta.url));
const localUv = path.join(root, '.tools/uv/bin', process.platform === 'win32' ? 'uv.exe' : 'uv');
const uv = process.env.PEIN_UV_EXECUTABLE ?? (existsSync(localUv) ? localUv : 'uv');

async function loginApi(request: APIRequestContext, person: { email: string; password: string }) {
  const auth = localAuth();
  const response = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
    headers: auth.headers,
    data: { email: person.email, password: person.password },
  });
  expect(response.status()).toBe(200);
  const { access_token: token } = (await response.json()) as { access_token: string };
  return { Authorization: `Bearer ${token}` };
}

test('SDR dashboard uses actual attempts, filters, compatible comparisons and pinned assignments', async ({
  page,
  request,
}, info) => {
  test.setTimeout(180_000);
  const manager = await account(request);
  const person = await account(request);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    const managerHeaders = await loginApi(request, manager);
    const sdrHeaders = await loginApi(request, person);
    const profileResponse = await request.get('http://127.0.0.1:8000/v1/me', {
      headers: sdrHeaders,
    });
    expect(profileResponse.status()).toBe(200);
    const profile = (await profileResponse.json()) as { id: string };
    const orgResponse = await request.post('http://127.0.0.1:8000/v1/organizations', {
      headers: managerHeaders,
      data: { name: 'Equipo dashboard', slug: `dashboard-${randomBytes(8).toString('hex')}` },
    });
    expect(orgResponse.status()).toBe(201);
    const org = (await orgResponse.json()) as { id: string };
    const base = `http://127.0.0.1:8000/v1/organizations/${org.id}`;
    const memberResponse = await request.post(`${base}/members`, {
      headers: managerHeaders,
      data: { user_id: profile.id, roles: ['SDR'] },
    });
    expect(memberResponse.status()).toBe(201);
    const member = (await memberResponse.json()) as { id: string };
    const members = (await (
      await request.get(`${base}/members`, { headers: managerHeaders })
    ).json()) as Array<{ id: string; roles: string[] }>;
    const owner = members.find((item) => item.roles.includes('OrganizationAdmin'))!;
    const draftResponse = await request.post(`${base}/scenarios`, {
      headers: managerHeaders,
      data: { title: 'Descubrimiento asignado', description: 'Escuchar y comprender el proceso.' },
    });
    expect(draftResponse.status()).toBe(201);
    const draft = (await draftResponse.json()) as components['schemas']['ScenarioBuilderResponse'];
    const publish = await request.post(`${base}/scenarios/${draft.id}/publish`, {
      headers: managerHeaders,
      data: { revision: draft.draft.revision },
    });
    expect(publish.status()).toBe(201);
    const version = (await publish.json()) as { id: string };
    execFileSync(
      uv,
      [
        'run',
        '--locked',
        '--directory',
        path.join(root, 'backend'),
        'python',
        '-m',
        'app.bootstrap.assign_local',
        '--organization',
        org.id,
        '--participant',
        member.id,
        '--scenario-version',
        version.id,
        '--assigned-by',
        owner.id,
      ],
      {
        cwd: root,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
        env: {
          ...process.env,
          UV_CACHE_DIR: path.join(root, '.cache/uv'),
        },
      },
    );
    const version2 = await request.post(`${base}/scenarios/${draft.id}/publish`, {
      headers: managerHeaders,
      data: { revision: draft.draft.revision },
    });
    expect(version2.status()).toBe(201);

    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page).toHaveTitle('Pein · Inicio');
    await expect(
      page.getByRole('heading', { name: 'Sin prácticas en este intervalo' }),
    ).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Mis asignaciones' })).toBeVisible();
    await expect(page.getByRole('link', { name: /Preparar llamada/ })).toHaveAttribute(
      'href',
      `/app/training/${draft.id}?version=${version.id}`,
    );

    for (let index = 0; index < 2; index++) {
      await page
        .getByRole('link', { name: index === 0 ? /Preparar llamada/ : /Volver a practicar/ })
        .click();
      const details = page.locator('.training-details');
      await details.getByText('Detalles de la práctica', { exact: true }).click();
      await expect(details.getByText(/· Versión 1 ·/)).toBeVisible();
      await page
        .getByLabel('Tu hipótesis')
        .fill('El proceso manual dificulta el trabajo del equipo.');
      await page.getByRole('button', { name: 'Practicar por texto' }).click();
      await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible();
      await page.getByLabel('Tu respuesta').fill('¿Cómo gestionáis actualmente este proceso?');
      await page.getByRole('button', { name: 'Enviar', exact: true }).click();
      await expect(page.locator('.transcript-turn.is-prospect')).toHaveCount(1);
      await page.getByRole('button', { name: 'Colgar' }).click();
      await page.getByRole('link', { name: 'Ver informe', exact: true }).click();
      await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible({
        timeout: 45_000,
      });
      await page.getByRole('link', { name: 'Entrenar', exact: true }).click();
      await page.getByRole('link', { name: 'Pein, inicio', exact: true }).click();
      await expect(page.locator('.dashboard-history li')).toHaveCount(index + 1);
    }
    // A separate assisted attempt uses the API/motor too; an active call remains resumable.
    const assisted = await request.post(`${base}/simulations`, {
      headers: sdrHeaders,
      data: {
        scenario_version_id: version.id,
        pain_hypothesis: 'Hipótesis asistida',
        coach_mode: 'ON',
      },
    });
    expect(assisted.status()).toBe(201);
    const call = (await assisted.json()) as { id: string; revision: number };
    expect(
      (
        await request.post(`${base}/simulations/${call.id}/end`, {
          headers: sdrHeaders,
          data: { expected_revision: call.revision },
        })
      ).status(),
    ).toBe(200);
    expect(
      (
        await request.post(`${base}/simulations/${call.id}/evaluation`, { headers: sdrHeaders })
      ).status(),
    ).toBe(202);
    expect(
      (
        await request.post(`${base}/simulations`, {
          headers: sdrHeaders,
          data: { scenario_version_id: version.id, pain_hypothesis: 'Llamada pendiente' },
        })
      ).status(),
    ).toBe(201);
    await page.getByRole('button', { name: 'Actualizar' }).click();
    await expect(page.locator('.dashboard-history li')).toHaveCount(4);
    await expect(page.getByRole('link', { name: /Retomar llamada/ })).toBeVisible();
    await expect(
      page.getByRole('region', { name: 'Progreso sin asistencia', exact: true }),
    ).toBeVisible();
    await expect(page.getByText('2 intentos compatibles', { exact: true })).toBeVisible();
    // Refetch once the independent worker has completed the assisted evaluation.
    await expect
      .poll(
        async () => {
          const result = await request.get(`${base}/simulations/${call.id}/evaluation`, {
            headers: sdrHeaders,
          });
          return ((await result.json()) as { status: string }).status;
        },
        { timeout: 45_000 },
      )
      .toBe('COMPLETED');
    await page.getByRole('button', { name: 'Actualizar' }).click();
    await expect(
      page.getByRole('region', { name: 'Progreso asistido', exact: true }),
    ).toBeVisible();
    await page.evaluate(() => window.scrollTo(0, 0));
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-14-${info.project.name}.png`,
        ),
      });
    }
    const progress = page.getByRole('region', { name: 'Progreso sin asistencia', exact: true });
    await progress.getByText('Consultar valores y abrir informes').click();
    await expect(progress.getByRole('link').first()).toBeVisible();
    await progress.evaluate((element) => element.scrollIntoView({ block: 'start' }));
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR) {
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-14-progress-${info.project.name}.png`,
        ),
      });
    }
    await page.getByRole('combobox', { name: 'Práctica', exact: true }).selectOption('ASSISTED');
    await page.getByRole('button', { name: 'Aplicar filtros' }).click();
    await expect(page.locator('.dashboard-history li')).toHaveCount(1);
    await expect(
      page.getByRole('region', { name: 'Progreso sin asistencia', exact: true }),
    ).toHaveCount(0);
    await page.getByRole('button', { name: 'Restablecer' }).click();
    await expect(page.locator('.dashboard-history li')).toHaveCount(4);
    await page.getByRole('link', { name: 'Ver historial', exact: true }).click();
    await expect(page).toHaveURL(/\/app\/history/);
    await expect(page).toHaveTitle('Pein · Historial');
    await expect(page.getByRole('heading', { name: 'Mi historial', exact: true })).toBeVisible();
    await page
      .getByRole('link', { name: /Ver informe/ })
      .first()
      .click();
    await expect(page).toHaveURL(/\/report\//);
    await expect(page.getByText('Puntuación global', { exact: true })).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    cleanup(manager.id);
    cleanup(person.id);
  }
});
