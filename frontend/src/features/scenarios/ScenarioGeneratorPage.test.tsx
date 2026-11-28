import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/client';
import type * as ScenariosApi from './api';
import { ScenarioGeneratorPage } from './ScenarioGeneratorPage';

const api = vi.hoisted(() => ({ getScenarioCatalog: vi.fn(), generateScenarioDraft: vi.fn() }));
vi.mock('./api', async (original) => ({ ...(await original<typeof ScenariosApi>()), ...api }));
vi.mock('../auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'manager' } } }),
}));
vi.mock('../workspace/context', () => ({
  useWorkspace: () => ({ selectedOrganizationId: 'org' }),
}));
function mount(client = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ScenarioGeneratorPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}
beforeEach(() => {
  api.getScenarioCatalog.mockReset();
  api.generateScenarioDraft.mockReset();
});
it('denies generator controls to staff without management permission', async () => {
  api.getScenarioCatalog.mockResolvedValue({ scenarios: [], permissions: ['scenario.read'] });
  mount();
  expect(await screen.findByText('Necesitas permiso para crear escenarios')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Generar borrador' })).not.toBeInTheDocument();
});
it('hides the form when reauthorization fails despite cached permissions', async () => {
  api.getScenarioCatalog.mockResolvedValue({ scenarios: [], permissions: ['scenario.manage'] });
  const client = mount();
  expect(await screen.findByLabelText('Situación comercial')).toBeVisible();
  api.getScenarioCatalog.mockRejectedValue(new ApiError(403, 'Permiso revocado'));
  await client.invalidateQueries();
  expect(await screen.findByText('Permiso revocado')).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByLabelText('Situación comercial')).not.toBeInTheDocument(),
  );
});
it('submits the selected brief once and displays a safe provider failure without publishing', async () => {
  api.getScenarioCatalog.mockResolvedValue({ scenarios: [], permissions: ['scenario.manage'] });
  api.generateScenarioDraft.mockRejectedValue(
    new ApiError(503, 'No se ha obtenido una propuesta válida.'),
  );
  mount();
  const description = await screen.findByLabelText('Situación comercial');
  await userEvent.type(
    description,
    'Descubrimiento de problemas comerciales en una empresa ficticia.',
  );
  await userEvent.selectOptions(screen.getByLabelText('Dificultad del escenario'), 'HARD');
  await userEvent.click(screen.getByRole('button', { name: 'Generar borrador' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'No se ha obtenido una propuesta válida.',
  );
  expect(api.generateScenarioDraft).toHaveBeenCalledTimes(1);
  expect(api.generateScenarioDraft).toHaveBeenCalledWith({}, 'org', {
    description: 'Descubrimiento de problemas comerciales en una empresa ficticia.',
    difficulty: 'HARD',
  });
});
