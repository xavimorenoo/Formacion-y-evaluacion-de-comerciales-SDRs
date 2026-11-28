import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchReadiness } from './api';

const ready = { status: 'ready', checks: [{ name: 'application', ready: true }] };

afterEach(() => vi.useRealTimers());

describe('readiness API boundary', () => {
  it('validates the API response and sends a no-store request', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>().mockResolvedValue(Response.json(ready));
    vi.stubGlobal('fetch', fetch);
    await expect(fetchReadiness(new AbortController().signal)).resolves.toEqual(ready);
    expect(fetch).toHaveBeenCalledWith(
      '/api/ready',
      expect.objectContaining({ cache: 'no-store' }),
    );
  });

  it('accepts a structured not-ready response with HTTP 503', async () => {
    const notReady = { status: 'not_ready', checks: [{ name: 'application', ready: false }] };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(notReady, { status: 503 })));
    await expect(fetchReadiness(new AbortController().signal)).resolves.toEqual(notReady);
  });

  it('rejects invalid or contradictory payloads rather than showing a connected state', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(Response.json({ status: 'ready', checks: [] })),
    );
    await expect(fetchReadiness(new AbortController().signal)).rejects.toThrow();
  });

  it('rejects unexpected HTTP errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('Unavailable', { status: 502 })));
    await expect(fetchReadiness(new AbortController().signal)).rejects.toThrow('HTTP 502');
  });

  it('aborts a stalled request after five seconds', async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener('abort', () =>
              reject(new DOMException('Aborted', 'AbortError')),
            );
          }),
      ),
    );
    const request = fetchReadiness(new AbortController().signal);
    const rejection = expect(request).rejects.toThrow('Aborted');
    await vi.advanceTimersByTimeAsync(5_000);
    await rejection;
  });
});
