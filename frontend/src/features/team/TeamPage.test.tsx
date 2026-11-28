import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/client';
import type * as TeamApi from './api';
import { TeamPage } from './TeamPage';
import type { Detail, Team } from './types';

const state = vi.hoisted(() => ({
  getTeam: vi.fn(),
  getDetail: vi.fn(),
  createAssignment: vi.fn(),
  cancelAssignment: vi.fn(),
  workspace: { selectedOrganizationId: 'org' },
}));
vi.mock('./api', async (original) => ({
  ...(await original<typeof TeamApi>()),
  getTeam: state.getTeam,
  getDetail: state.getDetail,
  createAssignment: state.createAssignment,
  cancelAssignment: state.cancelAssignment,
}));
vi.mock('../auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'manager' } } }),
}));
vi.mock('../workspace/context', () => ({ useWorkspace: () => state.workspace }));

function team(): Team {
  return {
    since: '2026-07-01T00:00:00Z',
    until: '2026-10-11T00:00:00Z',
    total_attempts: 0,
    sampled_attempts: 0,
    sample_limit: 500,
    sample_truncated: false,
    total_members: 1,
    page: 1,
    page_size: 20,
    members: [
      {
        member: { id: 'ana', display_name: 'Ana SDR' },
        total_attempts: 0,
        last_attempt_at: null,
        sampled_evaluations: 0,
        pending_assignments: 1,
      },
    ],
    series: [],
    comparisons: [],
    scenarios: [],
    versions_truncated: false,
    versions: [{ id: 'v1', scenario_id: 's1', title: 'Discovery publicada', number: 1 }],
    total_assignments: 1,
    assignment_page: 1,
    assignments: [
      {
        member: { id: 'ana', display_name: 'Ana SDR' },
        cancelled_at: null,
        assignment: {
          id: 'a1',
          scenario_id: 's1',
          scenario_version_id: 'v1',
          scenario_title: 'Discovery publicada',
          version_number: 1,
          assigned_at: '2026-10-01T00:00:00Z',
          due_at: null,
          completed_attempts: 0,
          available: true,
        },
      },
    ],
  };
}
function detail(): Detail {
  return {
    member: { id: 'ana', display_name: 'Ana SDR' },
    dashboard: {
      since: '2026-07-01T00:00:00Z',
      until: '2026-10-11T00:00:00Z',
      total_attempts: 2,
      sampled_attempts: 2,
      sample_limit: 500,
      sample_truncated: false,
      page: 1,
      page_size: 20,
      scenarios: [],
      assignments: [],
      series: [],
      history: (['RUNNING', 'ENDED'] as const).map(
        (status, index): Detail['dashboard']['history'][number] => ({
          simulation_id: `call-${index}`,
          scenario_id: 's1',
          scenario_version_id: 'v1',
          scenario_title: `Intento ${index}`,
          version_number: 1,
          started_at: '2026-10-09T10:00:00Z',
          ended_at: index ? '2026-10-09T10:01:00Z' : null,
          status,
          outcome: index ? 'INCOMPLETE' : null,
          needs_coach_resolution: false,
          evaluation_status: 'NOT_REQUESTED',
          overall: null,
          assisted: null,
        }),
      ),
    },
  };
}
function mount(route = '/app/team') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/app/team" element={<TeamPage />} />
          <Route path="/app/team/:participantId" element={<TeamPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  state.workspace.selectedOrganizationId = 'org';
  state.getTeam.mockResolvedValue(team());
  state.getDetail.mockResolvedValue(detail());
  state.createAssignment.mockResolvedValue(team().assignments[0]);
  state.cancelAssignment.mockResolvedValue({
    ...team().assignments[0],
    cancelled_at: '2026-10-10T12:00:00Z',
  });
});

describe('manager team dashboard', () => {
  it('requires an organization before querying and explains an empty cohort', async () => {
    state.workspace.selectedOrganizationId = '';
    mount();
    expect(screen.getByRole('heading', { name: 'Selecciona una organización' })).toBeVisible();
    expect(state.getTeam).not.toHaveBeenCalled();
  });

  it('preserves filters across roster pages and detail links', async () => {
    const data = team();
    data.total_members = 21;
    state.getTeam.mockResolvedValue(data);
    mount();
    const user = userEvent.setup();
    await screen.findByText('Sin prácticas en el intervalo');
    await user.type(screen.getByLabelText('Nombre del SDR'), 'Ana');
    await user.selectOptions(screen.getByLabelText('Escenario'), 's1');
    await user.selectOptions(screen.getByLabelText('Práctica'), 'ASSISTED');
    await user.click(screen.getByRole('button', { name: 'Aplicar filtros' }));
    await waitFor(() =>
      expect(state.getTeam.mock.lastCall?.slice(2, 5)).toMatchObject([
        { scenario: 's1', assistance: 'ASSISTED', page: 1 },
        'Ana',
        1,
      ]),
    );
    expect(screen.getByRole('link', { name: /Ver detalle/ })).toHaveAttribute(
      'href',
      expect.stringContaining('assistance=ASSISTED'),
    );
    await user.click(
      within(screen.getByRole('navigation', { name: 'Páginas del equipo' })).getByRole('button', {
        name: 'Siguiente',
      }),
    );
    await waitFor(() =>
      expect(state.getTeam.mock.lastCall?.[2]).toMatchObject({
        page: 2,
        scenario: 's1',
        assistance: 'ASSISTED',
      }),
    );
    expect(state.getTeam.mock.lastCall?.[3]).toBe('Ana');
  });

  it('creates a pinned assignment and requires explicit cancellation confirmation', async () => {
    mount();
    const user = userEvent.setup();
    await screen.findByRole('combobox', { name: 'SDR para asignar' });
    await user.click(screen.getByRole('button', { name: 'Asignar práctica' }));
    await waitFor(() =>
      expect(state.createAssignment).toHaveBeenCalledWith({}, 'org', 'ana', 'v1', null),
    );
    expect(await screen.findByText('Asignación guardada.')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Cancelar asignación' }));
    expect(state.cancelAssignment).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Conservar' }));
    expect(state.cancelAssignment).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Cancelar asignación' }));
    await user.click(screen.getByRole('button', { name: 'Confirmar cancelación' }));
    await waitFor(() => expect(state.cancelAssignment).toHaveBeenCalledWith({}, 'org', 'a1'));
    expect(await screen.findByText('Asignación cancelada.')).toBeVisible();
  });

  it('hides cached participants, assignments and version options when access is revoked', async () => {
    mount();
    await screen.findByText('Sin prácticas en el intervalo');
    state.getTeam.mockRejectedValue(new ApiError(403, 'Acceso revocado'));
    await userEvent.click(screen.getByRole('button', { name: 'Actualizar equipo' }));
    expect(await screen.findByText('Acceso revocado')).toBeVisible();
    expect(screen.queryByText('Ana SDR')).not.toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'Discovery publicada' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Asignar práctica' })).not.toBeInTheDocument();
  });

  it('offers only completed report links in the selected SDR detail', async () => {
    mount('/app/team/ana');
    expect(await screen.findByRole('heading', { name: 'Práctica de Ana SDR' })).toBeVisible();
    expect(state.getTeam).not.toHaveBeenCalled();
    expect(screen.getByText('Informe disponible al finalizar')).toBeVisible();
    expect(screen.queryByRole('link', { name: /Retomar llamada/ })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Ver informe/ })).toHaveAttribute(
      'href',
      '/team-report/org/ana/call-1',
    );
  });
});
