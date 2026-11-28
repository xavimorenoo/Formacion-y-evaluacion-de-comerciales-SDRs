import { useEffect, useState } from 'react';
import { createClient } from '@supabase/supabase-js';
import { useQueryClient } from '@tanstack/react-query';
import { Link, Outlet } from 'react-router';
import { apiRequest } from '../../shared/api/client';
import type { components } from '../../shared/api/schema';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { OfflinePage } from '../../shared/pwa/OfflinePage';
import { AuthContext, type AuthState } from './context';

export function AuthLayout() {
  const queryClient = useQueryClient();
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [error, setError] = useState('');
  const [connectionFailed, setConnectionFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    let cleanup = () => {};
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 10_000);
    void apiRequest<components['schemas']['AuthConfiguration']>(null, '/auth/config', {
      signal: controller.signal,
    })
      .then(async (config) => {
        if (cancelled) return;
        const client = createClient(config.url, config.publishable_key, {
          auth: { persistSession: false, autoRefreshToken: true, detectSessionInUrl: true },
        });
        let currentUser: string | undefined;
        const { data: listener } = client.auth.onAuthStateChange((_event, session) => {
          if (cancelled) return;
          if (currentUser !== session?.user.id) queryClient.clear();
          currentUser = session?.user.id;
          setAuth({ client, session });
        });
        cleanup = () => {
          listener.subscription.unsubscribe();
          client.auth.stopAutoRefresh();
        };
        const { data, error: sessionError } = await client.auth.getSession();
        if (!cancelled) {
          if (sessionError) setError('No se ha podido recuperar la sesión. Vuelve a entrar.');
          setAuth({ client, session: data.session });
        }
      })
      .catch((failure: unknown) => {
        if (cancelled) return;
        if (failure instanceof TypeError || controller.signal.aborted) setConnectionFailed(true);
        else setError('El acceso no está disponible. Comprueba que Pein está en marcha.');
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      cancelled = true;
      window.clearTimeout(timeout);
      controller.abort();
      cleanup();
      queryClient.clear();
    };
  }, [queryClient]);

  return (
    <>
      {connectionFailed ? (
        <OfflinePage />
      ) : auth ? (
        <AuthContext.Provider value={auth}>
          <Outlet />
        </AuthContext.Provider>
      ) : (
        <main className="auth-bootstrap">
          {error ? (
            <div>
              <ErrorState
                title="El acceso no está disponible"
                description={error}
                retry={() => window.location.reload()}
              />
              <Link to="/install">Instalación y ayuda de conexión</Link>
            </div>
          ) : (
            <LoadingState label="Preparando el acceso…" />
          )}
        </main>
      )}
    </>
  );
}
