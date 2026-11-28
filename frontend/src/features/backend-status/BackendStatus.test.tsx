import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { BackendStatus } from './BackendStatus';

const ready = { status: 'ready', checks: [{ name: 'application', ready: true }] };

function renderStatus() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  render(
    <QueryClientProvider client={client}>
      <BackendStatus />
    </QueryClientProvider>,
  );
}

describe('backend connection status', () => {
  it('renders loading and then the actual connected state', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(ready)));
    renderStatus();
    expect(screen.getByRole('button', { name: 'Comprobando…' })).toBeDisabled();
    expect(await screen.findByRole('heading', { name: 'Backend conectado' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'Volver a comprobar' })).toBeEnabled();
  });

  it('lets the user retry after a network failure and recover', async () => {
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(Response.json(ready));
    vi.stubGlobal('fetch', fetch);
    renderStatus();
    expect(await screen.findByText('No se puede conectar con el backend')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Volver a comprobar' }));
    expect(await screen.findByText('Backend conectado')).toBeVisible();
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('does not keep showing stale success after a failed refresh', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(Response.json(ready))
        .mockRejectedValueOnce(new TypeError('Offline')),
    );
    renderStatus();
    await screen.findByText('Backend conectado');
    await userEvent.click(screen.getByRole('button', { name: 'Volver a comprobar' }));
    expect(await screen.findByText('No se puede conectar con el backend')).toBeVisible();
    expect(screen.queryByText('Backend conectado')).not.toBeInTheDocument();
  });

  it('distinguishes an unavailable dependency from a network error', async () => {
    const notReady = { status: 'not_ready', checks: [{ name: 'application', ready: false }] };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(notReady, { status: 503 })));
    renderStatus();
    expect(await screen.findByText('El backend todavía no está preparado')).toBeVisible();
  });
});
