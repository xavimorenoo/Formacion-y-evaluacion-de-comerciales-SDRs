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
    const api = '/api/v1';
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
    await page.getByRole('link', { name: /^Preparar llamada:/ }).click();
    await page.getByLabel('Tu hipótesis').fill('Proceso comercial manual.');
    await page.getByRole('button', { name: 'Practicar por texto', exact: true }).click();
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

test('live voice interrupts playback and keeps the same practice when returning to text', async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  type TestWindow = Window & { voicePulse: () => void; liveTrack: MediaStreamTrack };
  await page.addInitScript(() => {
    const observed = window as unknown as TestWindow;
    navigator.mediaDevices.getUserMedia = async () => {
      const audio = new AudioContext();
      await audio.resume();
      const microphone = audio.createMediaStreamDestination();
      const signal = audio.createOscillator();
      const gain = audio.createGain();
      gain.gain.value = 0;
      signal.connect(gain).connect(microphone);
      signal.start();
      observed.liveTrack = microphone.stream.getAudioTracks()[0]!;
      observed.voicePulse = () => {
        gain.gain.setValueAtTime(0.3, audio.currentTime);
        gain.gain.setValueAtTime(0, audio.currentTime + 0.4);
      };
      return microphone.stream;
    };
  });
  const snapshot = page
    .waitForResponse(
      (response) =>
        response.ok() &&
        response.request().method() === 'GET' &&
        /^\/api\/v1\/organizations\/[^/]+\/simulations\/[^/]+$/.test(
          new URL(response.url()).pathname,
        ),
      { timeout: 90_000 },
    )
    .catch(() => null);
  const receipts: boolean[] = [];
  let bytes = 0;
  let session: { revision: number };
  await page.route('**/voice/config', (route) =>
    route.fulfill({ json: { realtime_enabled: true } }),
  );
  await page.routeWebSocket('**/voice/live', (socket) => {
    socket.onMessage((frame) => {
      if (typeof frame !== 'string') {
        expect(frame.byteLength).toBeLessThanOrEqual(8192);
        bytes += frame.byteLength;
        return;
      }
      const command = JSON.parse(frame);
      if (command.type === 'authenticate') {
        expect(typeof command.access_token).toBe('string');
        socket.send(
          JSON.stringify({ type: 'ready', revision: session.revision, input_sample_rate: 16000 }),
        );
      } else if (command.type === 'turn') {
        expect(command.expected_revision).toBe(session.revision);
        const wave = silentWave(4);
        socket.send(
          JSON.stringify({
            type: 'reply',
            command_id: command.command_id,
            mime_type: 'audio/wav',
            byte_count: wave.length,
          }),
        );
        for (let offset = 0; offset < wave.length; offset += 8192) {
          socket.send(wave.subarray(offset, offset + 8192));
        }
        socket.send(JSON.stringify({ type: 'reply_end', command_id: command.command_id }));
      } else if (command.type === 'playback') {
        receipts.push(command.completed);
        socket.send(JSON.stringify({ type: 'session', session }));
      }
    });
  });
  const fixture = await openCall(page, request);
  try {
    const callUrl = page.url();
    const response = await snapshot;
    expect(response, 'La app debe haber recuperado el intento por su API.').not.toBeNull();
    session = await response!.json();
    await page.getByRole('button', { name: 'Activar voz', exact: true }).click();
    await page.getByRole('button', { name: 'Activar micrófono', exact: true }).click();
    await expect(page.getByText('El comprador está escuchando', { exact: true })).toBeVisible();
    await page.evaluate(() => (window as unknown as TestWindow).voicePulse());
    await expect(page.getByText('El comprador está hablando', { exact: true })).toBeVisible();
    await page.evaluate(() => (window as unknown as TestWindow).voicePulse());
    await expect.poll(() => receipts).toEqual([false]);
    expect(bytes).toBeGreaterThan(0);
    await page.getByRole('button', { name: 'Silenciar', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Activar micrófono' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await page.getByRole('button', { name: 'Pasar a texto', exact: true }).click();
    await expect(page.getByRole('textbox', { name: 'Tu respuesta' })).toBeEnabled();
    await expect(page).toHaveURL(callUrl);
    expect(await page.evaluate(() => (window as unknown as TestWindow).liveTrack.readyState)).toBe(
      'ended',
    );
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        throw new DOMException('Denied', 'NotAllowedError');
      };
    });
    await page.getByRole('button', { name: 'Activar voz', exact: true }).click();
    await page.getByRole('button', { name: 'Activar micrófono', exact: true }).click();
    await expect(page.getByRole('alert')).toHaveText(
      'El micrófono está bloqueado. Puedes continuar por texto.',
    );
    await expect(page.getByRole('textbox', { name: 'Tu respuesta' })).toBeEnabled();
    await expect(page).toHaveURL(callUrl);
  } finally {
    cleanup(fixture.person.id);
  }
});

function silentWave(seconds: number) {
  const sampleRate = 16_000;
  const bytes = seconds * sampleRate * 2;
  const wave = Buffer.alloc(44 + bytes);
  wave.write('RIFF', 0);
  wave.writeUInt32LE(36 + bytes, 4);
  wave.write('WAVEfmt ', 8);
  wave.writeUInt32LE(16, 16);
  wave.writeUInt16LE(1, 20);
  wave.writeUInt16LE(1, 22);
  wave.writeUInt32LE(sampleRate, 24);
  wave.writeUInt32LE(sampleRate * 2, 28);
  wave.writeUInt16LE(2, 32);
  wave.writeUInt16LE(16, 34);
  wave.write('data', 36);
  wave.writeUInt32LE(bytes, 40);
  return wave;
}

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
    await page.getByRole('button', { name: 'Pasar a texto', exact: true }).click();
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
    await page.getByRole('button', { name: 'Colgar', exact: true }).click();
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
    await page.getByRole('button', { name: 'Pasar a texto', exact: true }).click();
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
    await expect(page.getByRole('button', { name: 'Colgar', exact: true })).toBeEnabled();
    await page.getByRole('button', { name: 'Colgar', exact: true }).click();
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
