import type { SupabaseClient } from '@supabase/supabase-js';
import { ApiError, apiRequest } from '../../shared/api/client';
import { apiBaseUrl } from '../../shared/config/environment';
import type { CaptureCallbacks, VoiceConfig, VoiceTranscript, VoiceTransport } from './types';

const path = (organization: string, simulation: string) =>
  `/organizations/${organization}/simulations/${simulation}/voice`;

export function getVoiceConfig(
  client: SupabaseClient,
  organization: string,
  simulation: string,
  signal: AbortSignal,
) {
  return apiRequest<VoiceConfig>(client, `${path(organization, simulation)}/config`, { signal });
}

export async function connectVoice(
  client: SupabaseClient,
  organization: string,
  simulation: string,
  revision: number,
  mime: string,
  callbacks: CaptureCallbacks,
): Promise<VoiceTransport> {
  const { data, error } = await client.auth.getSession();
  if (error || !data.session) throw new Error('La sesión ha terminado. Vuelve a entrar.');
  const url = new URL(
    `${apiBaseUrl}/v1${path(organization, simulation)}/capture`,
    window.location.href,
  );
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  const socket = new WebSocket(url);
  let completed = false;
  let settled = false;
  let accept!: () => void;
  let reject!: (error: Error) => void;
  const ready = new Promise<void>((resolve, fail) => {
    accept = resolve;
    reject = fail;
  });
  function fail(message: string) {
    if (completed) return;
    completed = true;
    if (!settled) {
      settled = true;
      reject(new Error(message));
    }
    callbacks.error(message);
    socket.close();
  }
  const deadline = window.setTimeout(
    () => fail('La conexión de voz ha agotado su tiempo. Continúa por texto.'),
    80_000,
  );
  socket.addEventListener('open', () => {
    if (completed) {
      socket.close();
      return;
    }
    socket.send(JSON.stringify({ type: 'authenticate', access_token: data.session?.access_token }));
    socket.send(JSON.stringify({ type: 'start', expected_revision: revision, mime_type: mime }));
  });
  socket.addEventListener('message', (event) => {
    if (completed) return;
    try {
      if (typeof event.data !== 'string' || event.data.length > 12_000) throw new Error();
      const value: unknown = JSON.parse(event.data);
      if (!value || typeof value !== 'object' || !('type' in value)) throw new Error();
      if (value.type === 'ready') {
        settled = true;
        accept();
      } else if (value.type === 'transcribing') callbacks.state('transcribing');
      else if (value.type === 'error')
        fail(
          'detail' in value && typeof value.detail === 'string'
            ? value.detail
            : 'No se pudo transcribir. Continúa por texto.',
        );
      else if (value.type === 'transcript') {
        const transcript = value as VoiceTranscript & { type: string };
        if (
          typeof transcript.text !== 'string' ||
          !transcript.text.trim() ||
          transcript.text.length > 2000 ||
          typeof transcript.capture_id !== 'string'
        )
          throw new Error();
        completed = true;
        window.clearTimeout(deadline);
        callbacks.transcript(transcript);
        callbacks.state('review');
      }
    } catch {
      fail('La respuesta de voz no es válida. Continúa por texto.');
    }
  });
  socket.addEventListener('close', () => {
    window.clearTimeout(deadline);
    if (!completed) fail('Se ha perdido la conexión de voz. Puedes continuar por texto.');
  });
  socket.addEventListener('error', () => fail('No se pudo conectar la voz. Continúa por texto.'));
  return {
    ready,
    send(chunk) {
      if (socket.readyState !== WebSocket.OPEN || socket.bufferedAmount > 512 * 1024)
        throw new Error('La conexión de voz es demasiado lenta. Continúa por texto.');
      socket.send(chunk);
    },
    finish(duration) {
      socket.send(JSON.stringify({ type: 'finish', duration_ms: duration }));
    },
    close() {
      completed = true;
      window.clearTimeout(deadline);
      if (!settled) {
        settled = true;
        reject(new Error('Grabación cancelada.'));
      }
      if (socket.readyState !== WebSocket.CONNECTING) socket.close();
    },
  };
}

export async function getSpeech(
  client: SupabaseClient,
  organization: string,
  simulation: string,
  turn: string,
  signal: AbortSignal,
): Promise<Blob> {
  const { data, error } = await client.auth.getSession();
  if (error || !data.session) throw new ApiError(401, 'Inicia sesión para continuar.');
  const response = await fetch(`${apiBaseUrl}/v1${path(organization, simulation)}/speech/${turn}`, {
    headers: { Authorization: `Bearer ${data.session.access_token}` },
    cache: 'no-store',
    signal,
  });
  if (!response.ok || !response.body) {
    if (response.status === 401) await client.auth.signOut({ scope: 'local' });
    throw new Error('No se pudo reproducir el audio. La respuesta sigue en texto.');
  }
  const reader = response.body.getReader();
  const parts: Uint8Array<ArrayBuffer>[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > 10 * 1024 * 1024) throw new Error('La respuesta de audio supera los límites.');
      parts.push(new Uint8Array(value));
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
  return new Blob(parts, { type: 'audio/wav' });
}
