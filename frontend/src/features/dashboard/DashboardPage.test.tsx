import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/client';
import type * as DashboardApi from './api';
import { DashboardPage } from './DashboardPage';
import type { Dashboard } from './types';
import { filterQuery, readFilters } from './types';

const state = vi.hoisted(() => ({
  getDashboard: vi.fn(),
  workspace: { selectedOrganizationId: 'org', profile: { display_name: 'Ana' } },
}));
vi.mock('./api', async (original) => ({
  ...(await original<typeof DashboardApi>()),
  getDashboard: state.getDashboard,
}));
vi.mock('../auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'ana' } } }),
}));
vi.mock('../workspace/context', () => ({ useWorkspace: () => state.workspace }));

function dashboard(): Dashboard {
  return {
    since: '2026-07-01T00:00:00Z',
    until: '2026-10-10T00:00:00Z',
    total_attempts: 1,
    sampled_attempts: 1,
    sample_limit: 500,
    sample_truncated: false,
    page: 1,
    page_size: 20,
    history: [
      {
        simulation_id: 'call',
        scenario_id: 'scenario',
        scenario_version_id: 'v1',
        scenario_title: 'Discovery privada',
        version_number: 1,
        started_at: '2026-10-09T10:00:00Z',
        ended_at: null,
        status: 'RUNNING',
        outcome: null,
        needs_coach_resolution: false,
        evaluation_status: 'NOT_REQUESTED',
        overall: null,
        assisted: null,
      },
    ],
    series: [],
    scenarios: [{ id: 'scenario', title: 'Discovery privada' }],
    assignments: [],
  };
}

function mount(route = '/app') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  const view = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...view, client };
}

beforeEach(() => {
  state.getDashboard.mockReset().mockResolvedValue(dashboard());
  state.workspace.selectedOrganizationId = 'org';
});

describe('private SDR dashboard', () => {
  it('handles an account with no organization without querying a tenant', () => {
    state.workspace.selectedOrganizationId = '';
    mount();
    expect(screen.getByRole('heading', { name: 'Tu espacio está preparado' })).toBeVisible();
    expect(state.getDashboard).not.toHaveBeenCalled();
  });

  it('links active calls and retains missing scores as N/A', async () => {
    mount();
    expect(await screen.findByRole('heading', { name: 'Discovery privada' })).toBeVisible();
    expect(screen.getByText('N/A')).toBeVisible();
    expect(screen.getByRole('link', { name: /Retomar llamada/ })).toHaveAttribute(
      'href',
      '/simulation/org/call',
    );
    expect(
      screen.getByRole('heading', { name: 'Aún no hay puntuaciones para analizar' }),
    ).toBeVisible();
  });

  it('applies server filters and paginates while preserving the selection', async () => {
    const data = dashboard();
    data.total_attempts = 21;
    state.getDashboard.mockResolvedValue(data);
    const user = userEvent.setup();
    mount('/app/history');
    await screen.findByRole('heading', { name: 'Discovery privada' });
    await user.selectOptions(screen.getByLabelText('Escenario'), 'scenario');
    await user.selectOptions(screen.getByLabelText('Práctica'), 'ASSISTED');
    await user.click(screen.getByRole('button', { name: 'Aplicar filtros' }));
    await waitFor(() =>
      expect(state.getDashboard.mock.lastCall?.[2]).toMatchObject({
        scenario: 'scenario',
        assistance: 'ASSISTED',
        page: 1,
      }),
    );
    await user.click(screen.getByRole('button', { name: 'Siguiente' }));
    await waitFor(() =>
      expect(state.getDashboard.mock.lastCall?.[2]).toMatchObject({
        scenario: 'scenario',
        assistance: 'ASSISTED',
        page: 2,
      }),
    );
  });

  it('hides cached tenant data including filter options after access is revoked', async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByRole('heading', { name: 'Discovery privada' });
    state.getDashboard.mockRejectedValue(new ApiError(403, 'Acceso revocado'));
    await user.click(screen.getByRole('button', { name: 'Actualizar' }));
    expect(await screen.findByText('Acceso revocado')).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Discovery privada' })).not.toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'Discovery privada' })).not.toBeInTheDocument();
    state.getDashboard.mockResolvedValue(dashboard());
    await user.click(screen.getByRole('button', { name: /Reintentar/ }));
    expect(await screen.findByRole('heading', { name: 'Discovery privada' })).toBeVisible();
  });

  it('shows exact assignment versions, archive state and the sample limit', async () => {
    const data = dashboard();
    data.sample_truncated = true;
    data.total_attempts = 501;
    data.assignments = [
      {
        id: 'assignment',
        scenario_id: 's1',
        scenario_version_id: 'version-1',
        scenario_title: 'Asignada',
        version_number: 1,
        assigned_at: '2026-10-01T00:00:00Z',
        due_at: null,
        completed_attempts: 0,
        available: true,
      },
      {
        id: 'archived',
        scenario_id: 's2',
        scenario_version_id: 'v2',
        scenario_title: 'Archivada',
        version_number: 2,
        assigned_at: '2026-10-01T00:00:00Z',
        due_at: null,
        completed_attempts: 0,
        available: false,
      },
    ];
    state.getDashboard.mockResolvedValue(data);
    mount();
    expect(await screen.findByRole('link', { name: /Preparar llamada/ })).toHaveAttribute(
      'href',
      '/app/training/s1?version=version-1',
    );
    expect(screen.getByText('Escenario archivado')).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('500 prácticas más recientes');
  });

  it('switches organization with a new query key and does not retain private results', async () => {
    const view = mount();
    await screen.findByRole('heading', { name: 'Discovery privada' });
    state.workspace.selectedOrganizationId = 'other';
    state.getDashboard.mockResolvedValue({
      ...dashboard(),
      history: [],
      scenarios: [],
      total_attempts: 0,
    });
    view.rerender(
      <QueryClientProvider client={view.client}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await waitFor(() => expect(state.getDashboard.mock.lastCall?.[1]).toBe('other'));
    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'Discovery privada' })).not.toBeInTheDocument(),
    );
  });
});

it('treats the chosen final date as inclusive UTC and normalizes invalid navigation', () => {
  const filters = readFilters(
    new URLSearchParams('from=2026-01-01&to=2026-01-31&page=-1&assistance=invalid'),
  );
  const query = new URLSearchParams(filterQuery(filters));
  expect(query.get('until')).toBe('2026-02-01T00:00:00.000Z');
  expect(filters.page).toBe(1);
  expect(filters.assistance).toBe('ALL');
});
