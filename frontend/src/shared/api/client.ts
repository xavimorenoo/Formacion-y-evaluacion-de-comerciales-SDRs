import type { SupabaseClient } from '@supabase/supabase-js';
import { apiBaseUrl } from '../config/environment';

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function apiRequest<T>(
  client: SupabaseClient | null,
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set('Accept', 'application/json');
  if (options.body) headers.set('Content-Type', 'application/json');
  if (client) {
    const { data, error } = await client.auth.getSession();
    if (error || !data.session) throw new ApiError(401, 'Inicia sesión para continuar.');
    headers.set('Authorization', `Bearer ${data.session.access_token}`);
  }
  const response = await fetch(`${apiBaseUrl}/v1${path}`, {
    ...options,
    headers,
    cache: 'no-store',
    signal: options.signal ?? AbortSignal.timeout(10_000),
  });
  if (!response.ok) {
    if (response.status === 401 && client) await client.auth.signOut({ scope: 'local' });
    const body: unknown = await response.json().catch(() => null);
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null;
    throw new ApiError(
      response.status,
      typeof detail === 'string'
        ? detail
        : 'No se pudo completar la operación. Revisa los datos e inténtalo de nuevo.',
    );
  }
  return response.json() as Promise<T>;
}
