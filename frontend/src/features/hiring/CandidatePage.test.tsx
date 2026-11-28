import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/client';
import type { Assessment } from './api';
import type * as HiringApi from './api';
import { CandidatePage } from './CandidatePage';

const api = vi.hoisted(() => ({ getOwnAssessments: vi.fn(), startAssessment: vi.fn() }));
vi.mock('./api', async (original) => ({ ...(await original<typeof HiringApi>()), ...api }));
vi.mock('../auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'candidate' } } }),
}));
function assessment(): Assessment {
  return {
    id: 'battery',
    organization_id: 'org',
    candidate_name: 'Ana candidata',
    email: 'ana@example.test',
    status: 'IN_PROGRESS',
    expires_at: '2026-10-20T10:00:00Z',
    results_policy: 'WITHHELD',
    accepted_at: '2026-10-10T10:00:00Z',
    slots: [1, 2].map((position) => ({
      id: `slot-${position}`,
      position,
      scenario_version_id: `version-${position}`,
      scenario_title: 'Discovery',
      version_number: 1,
      simulation_id: null,
      status: 'NOT_STARTED',
      available: true,
      public_brief: {
        company_name: 'Empresa',
        sector: 'Industria',
        prospect_name: 'Prospecto',
        prospect_role: 'Director',
        description: 'Público',
        offered_product: 'Producto',
        public_information: [],
        context: [],
      },
    })),
  };
}
function mount() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <CandidatePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  api.getOwnAssessments.mockReset();
  api.startAssessment.mockReset();
});
it('hides cached candidate data when access fails on refresh', async () => {
  api.getOwnAssessments.mockResolvedValue([assessment()]);
  mount();
  expect(await screen.findByText('Ana candidata')).toBeVisible();
  api.getOwnAssessments.mockRejectedValue(new ApiError(403, 'Acceso revocado'));
  await userEvent.click(screen.getByRole('button', { name: 'Actualizar pruebas' }));
  expect(await screen.findByText('Acceso revocado')).toBeVisible();
  await waitFor(() => expect(screen.queryByText('Ana candidata')).not.toBeInTheDocument());
});
it('offers no call controls or report links for a revoked battery', async () => {
  api.getOwnAssessments.mockResolvedValue([{ ...assessment(), status: 'REVOKED' }]);
  mount();
  expect(await screen.findByText('Ana candidata')).toBeVisible();
  expect(screen.queryByRole('button', { name: /Iniciar prueba/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /Ver informe/ })).not.toBeInTheDocument();
});
it('shows completed reports only with the sharing policy', async () => {
  const item = assessment();
  item.status = 'COMPLETED';
  item.results_policy = 'AFTER_COMPLETION';
  item.slots = item.slots.map((slot) => ({
    ...slot,
    status: 'ENDED',
    simulation_id: `call-${slot.position}`,
  }));
  api.getOwnAssessments.mockResolvedValue([item]);
  mount();
  expect(await screen.findByRole('link', { name: 'Ver informe de la prueba 1' })).toHaveAttribute(
    'href',
    '/candidate-report/org/battery/call-1',
  );
  expect(screen.queryByRole('button', { name: /Iniciar prueba/ })).not.toBeInTheDocument();
});
