import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { expect, test, type Page, type APIRequestContext } from '@playwright/test';
import { account, cleanup, localAuth } from './local-auth';

test.use({
  permissions: ['microphone'],
  launchOptions: {
    args: ['--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required'],
  },
});

async function openCall(page: Page, request: APIRequestContext) {
  const person = await account(request);
  try {
    const auth = localAuth();
    const login = await request.post(`${auth.url}/auth/v1/token?grant_type=password`, {
      headers: auth.headers,
      data: { email: person.email, password: person.password },
    });
    const { access_token: token } = (await login.json()) as { access_token: string };
    const headers = { Authorization: `Bearer ${token}` };
    const api = 'http://127.0.0.1:8000/v1';
    const orgResponse = await request.post(`${api}/organizations`, {
      headers,
      data: { name: 'Laboratorio de voz', slug: `voice-${randomBytes(8).toString('hex')}` },
    });
    expect(orgResponse.status()).toBe(201);
    const org = (await orgResponse.json()) as { id: string };
    const draft = await request.post(`${api}/organizations/${org.id}/scenarios`, {
      headers,
      data: {
        title: 'Descubrimiento por voz',
        description: 'Practicar preguntas y escuchar al prospecto.',
      },
    });
    expect(draft.status()).toBe(201);
    const scenario = (await draft.json()) as { id: string };
    const published = await request.post(
      `${api}/organizations/${org.id}/scenarios/${scenario.id}/publish`,
      { headers, data: { revision: 1 } },
    );
    expect(published.status()).toBe(201);
    await page.goto('/login');
    await page.getByLabel('Correo electrónico').fill(person.email);
    await page.getByLabel('Contraseña', { exact: true }).fill(person.password);
    await page.getByRole('button', { name: 'Entrar', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Buenos días/ })).toBeVisible({
      timeout: 15_000,
    });
    await page
      .locator('#main-content')
      .getByRole('link', { name: 'Entrenar', exact: true })
      .click();
    await page.getByRole('link', { name: 'Preparar llamada', exact: true }).click();
    await page.getByLabel('¿Cuál es tu hipótesis de dolor?').fill('Proceso comercial manual.');
    await page.getByRole('button', { name: 'Iniciar llamada', exact: true }).click();
    await expect(page).toHaveURL(/\/simulation\/[^/]+\/[^/]+$/);
    const call = { id: new URL(page.url()).pathname.split('/').at(-1)! };
    return { person, org, call, headers, api };
  } catch (error) {
    cleanup(person.id);
    throw error;
  }
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const observed = window as unknown as { voiceTracks: MediaStreamTrack[]; voicePlayed: boolean };
    observed.voiceTracks = [];
    observed.voicePlayed = false;
    const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (options) => {
      const stream = await original(options);
      observed.voiceTracks.push(...stream.getAudioTracks());
      return stream;
    };
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function () {
      const result = play.call(this);
      void result.then(
        () => {
          observed.voicePlayed = true;
        },
        () => undefined,
      );
      return result;
    };
  });
});

test('voice streams microphone, reviews transcript, confirms turn and plays TTS', async ({
  page,
  request,
}, info) => {
  test.setTimeout(90_000);
  const errors: string[] = [];
  const frames: (string | Buffer)[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) errors.push(message.text());
  });
  page.on('websocket', (socket) => {
    if (socket.url().endsWith('/voice/capture'))
      socket.on('framesent', (frame) => frames.push(frame.payload));
  });
  page.on('dialog', (dialog) => void dialog.accept());
  const fixture = await openCall(page, request);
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
          `checkpoint-18-${name}-${info.project.name}.png`,
        ),
      });
  }
  try {
    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page).toHaveURL(/\/simulation\//);
    await expect(page).toHaveTitle('Pein · Llamada · Descubrimiento por voz');
    await page.getByRole('button', { name: 'Activar voz', exact: true }).click();
    await expect(page.getByText(/Transcripción de ejemplo fijo/)).toBeVisible();
    await snapshot('ready');
    await page.getByRole('button', { name: 'Grabar respuesta', exact: true }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Grabando tu respuesta' }),
    ).toBeVisible();
    await expect
      .poll(() => frames.filter((frame) => typeof frame !== 'string').length)
      .toBeGreaterThan(0);
    expect(
      frames.filter((frame) => typeof frame === 'string').some((frame) => frame.includes('finish')),
    ).toBe(false);
    await snapshot('recording');
    await page.getByRole('button', { name: 'Silenciar micrófono', exact: true }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Micrófono silenciado' }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Activar micrófono', exact: true }).click();
    await page.getByRole('button', { name: 'Detener y transcribir', exact: true }).click();
    await expect(page.getByLabel('Tu respuesta')).toHaveValue(/gestionáis actualmente/, {
      timeout: 35_000,
    });
    await expect(page.getByText(/Revisa el texto antes de enviar/)).toBeVisible();
    await expect
      .poll(() =>
        page.evaluate(() =>
          (window as unknown as { voiceTracks: MediaStreamTrack[] }).voiceTracks.every(
            (track) => track.readyState === 'ended',
          ),
        ),
      )
      .toBe(true);
    const initial = await request.get(
      `${fixture.api}/organizations/${fixture.org.id}/simulations/${fixture.call.id}`,
      { headers: fixture.headers },
    );
    expect((await initial.json()).turns).toHaveLength(0);
    await page.getByLabel('Tu respuesta').scrollIntoViewIfNeeded();
    await snapshot('review');
    await page.getByLabel('Tu respuesta').fill('Hola, ¿cómo gestionáis este proceso?');
    const speech = page.waitForResponse((response) => response.url().includes('/voice/speech/'));
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.locator('.transcript-turn')).toHaveCount(2);
    expect((await speech).status()).toBe(200);
    await expect
      .poll(() => page.evaluate(() => (window as unknown as { voicePlayed: boolean }).voicePlayed))
      .toBe(true);
    await snapshot('confirmed');
    await page.getByRole('button', { name: 'Grabar respuesta', exact: true }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Grabando tu respuesta' }),
    ).toBeVisible();
    await page.getByRole('button', { name: 'Continuar por texto', exact: true }).click();
    await expect(page.getByRole('region', { name: 'Controles de voz' })).toHaveCount(0);
    await expect
      .poll(() =>
        page.evaluate(() =>
          (window as unknown as { voiceTracks: MediaStreamTrack[] }).voiceTracks.every(
            (track) => track.readyState === 'ended',
          ),
        ),
      )
      .toBe(true);
    await page.getByLabel('Tu respuesta').fill('Gracias, sigamos con el proceso actual.');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.locator('.transcript-turn')).toHaveCount(4);
    await page.getByRole('button', { name: 'Finalizar llamada', exact: true }).click();
    await expect(page.getByText('Práctica finalizada', { exact: true })).toBeVisible();
    const report = await request.get(
      `${fixture.api}/organizations/${fixture.org.id}/simulations/${fixture.call.id}/report`,
      { headers: fixture.headers },
    );
    const statistics = (await report.json()).voice_statistics;
    expect(statistics.status).toBe('PARTIAL');
    expect(statistics.covered_turns).toBe(2);
    expect(statistics.sdr_percent).toBeNull();
    expect(errors).toEqual([]);
  } finally {
    cleanup(fixture.person.id);
  }
});

test('denied microphone retains the text fallback', async ({ page, request }, info) => {
  test.setTimeout(60_000);
  const fixture = await openCall(page, request);
  try {
    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible({
      timeout: 15_000,
    });
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        throw new DOMException('Denied in test', 'NotAllowedError');
      };
    });
    await page.getByRole('button', { name: 'Activar voz', exact: true }).click();
    await page.getByRole('button', { name: 'Grabar respuesta', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText('Permiso de micrófono denegado');
    await expect(page.getByLabel('Tu respuesta')).toBeEnabled();
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-18-denied-${info.project.name}.png`,
        ),
      });
    await page.getByRole('button', { name: 'Continuar por texto', exact: true }).click();
    await page.getByLabel('Tu respuesta').fill('Hola, ¿cómo trabajáis actualmente?');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await expect(page.locator('.transcript-turn')).toHaveCount(2);
  } finally {
    cleanup(fixture.person.id);
  }
});

test('a complete voice call reports participation by audio duration', async ({
  page,
  request,
}, info) => {
  test.setTimeout(90_000);
  let audioFrames = 0;
  page.on('websocket', (socket) => {
    if (socket.url().endsWith('/voice/capture'))
      socket.on('framesent', (frame) => {
        if (typeof frame.payload !== 'string') audioFrames += 1;
      });
  });
  const fixture = await openCall(page, request);
  page.on('dialog', (dialog) => void dialog.accept());
  try {
    await expect(page.getByRole('status').filter({ hasText: 'Conectado' })).toBeVisible({
      timeout: 15_000,
    });
    await page.getByRole('button', { name: 'Activar voz', exact: true }).click();
    await page.getByRole('button', { name: 'Grabar respuesta', exact: true }).click();
    await expect(
      page.getByRole('status').filter({ hasText: 'Grabando tu respuesta' }),
    ).toBeVisible();
    await expect
      .poll(() =>
        page.evaluate(() =>
          (window as unknown as { voiceTracks: MediaStreamTrack[] }).voiceTracks.some(
            (track) => track.readyState === 'live',
          ),
        ),
      )
      .toBe(true);
    await expect.poll(() => audioFrames).toBeGreaterThan(0);
    await page.getByRole('button', { name: 'Detener y transcribir', exact: true }).click();
    await expect(page.getByLabel('Tu respuesta')).toHaveValue(/gestionáis actualmente/, {
      timeout: 35_000,
    });
    const speech = page.waitForResponse((response) => response.url().includes('/voice/speech/'));
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    expect((await speech).status()).toBe(200);
    await expect(
      page.getByRole('button', { name: 'Finalizar llamada', exact: true }),
    ).toBeEnabled();
    await page.getByRole('button', { name: 'Finalizar llamada', exact: true }).click();
    await page.getByRole('link', { name: 'Ver informe', exact: true }).click();
    await expect(page.getByText(/Por duración de audio registrado:/)).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByText(/Duraciones del modo de prueba/)).toBeVisible();
    await page.getByText(/Por duración de audio registrado:/).scrollIntoViewIfNeeded();
    if (process.env.PEIN_E2E_SCREENSHOTS_DIR)
      await page.screenshot({
        path: path.join(
          process.env.PEIN_E2E_SCREENSHOTS_DIR,
          `checkpoint-18-report-${info.project.name}.png`,
        ),
      });
  } finally {
    cleanup(fixture.person.id);
  }
});
