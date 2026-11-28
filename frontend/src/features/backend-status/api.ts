import { apiBaseUrl } from '../../shared/config/environment';
import { readinessSchema } from './schema';
import type { Readiness } from './schema';

export async function fetchReadiness(signal: AbortSignal): Promise<Readiness> {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal.addEventListener('abort', abort, { once: true });
  if (signal.aborted) controller.abort();
  const timeout = setTimeout(abort, 5_000);

  try {
    const response = await fetch(`${apiBaseUrl}/ready`, {
      signal: controller.signal,
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok && response.status !== 503) {
      throw new Error(`El servidor ha respondido con HTTP ${response.status}.`);
    }
    const body: unknown = await response.json();
    const readiness = readinessSchema.parse(body);
    if (response.status === 503 && readiness.status !== 'not_ready') {
      throw new Error('El servidor ha devuelto un estado inconsistente.');
    }
    return readiness;
  } finally {
    clearTimeout(timeout);
    signal.removeEventListener('abort', abort);
  }
}
