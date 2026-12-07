import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { expect, it, vi } from 'vitest';
import { TrainingPage } from '../../features/simulations/TrainingPage';
import { AppShell } from './AppShell';

vi.mock('../../features/auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'rep' } } }),
}));

vi.mock('../../features/simulations/BriefingPage', () => ({
  BriefingPage: ({ organizationId }: { organizationId: string }) => <p>{organizationId}</p>,
}));

vi.mock('../../shared/api/client', () => ({
  apiRequest: vi.fn(async (_client, path: string) => {
    if (path === '/me') return { display_name: 'Ana' };
    if (path === '/organizations') {
      return [
        { id: 'north', name: 'Norte' },
        { id: 'south', name: 'Sur' },
      ];
    }
    if (path === '/organizations/north') return { permissions: ['scenario.manage'] };
    if (path === '/organizations/south') return { permissions: [] };
    if (path.endsWith('/training')) {
      const north = path === '/organizations/north/training';
      return {
        scenarios: [
          {
            scenario_id: north ? 'first' : 'second',
            title: north ? 'Práctica Norte' : 'Práctica Sur',
            company_name: north ? 'Norte' : 'Sur',
            prospect_role: 'Responsable comercial',
            sector: north ? 'Logística' : 'Educación',
            difficulty: 'EASY',
          },
        ],
      };
    }
    throw new Error(`Unexpected request: ${path}`);
  }),
}));

it('keeps the catalog, switcher and permissions aligned when going back across organizations', async () => {
  const router = createMemoryRouter(
    [
      {
        path: '/app',
        element: <AppShell />,
        children: [{ path: 'training/:scenarioId?', element: <TrainingPage /> }],
      },
    ],
    {
      initialEntries: ['/app/training?organization=north'],
    },
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );

  const switchers = () => screen.getAllByRole('combobox', { name: 'Organización activa' });
  const sector = () => screen.getByRole('combobox', { name: 'Sector' });
  const firstPractice = await screen.findByRole('link', {
    name: 'Preparar llamada: Práctica Norte',
  });
  expect(firstPractice).toBeVisible();
  expect(await screen.findAllByText('Gestión')).toHaveLength(2);
  await user.selectOptions(sector(), 'Logística');
  await user.click(firstPractice);

  await user.selectOptions(switchers()[0]!, 'south');
  expect(await screen.findByRole('link', { name: 'Preparar llamada: Práctica Sur' })).toBeVisible();
  expect(sector()).toHaveValue('');
  expect(screen.queryAllByText('Gestión')).toHaveLength(0);

  await act(() => router.navigate(-1));
  expect(
    await screen.findByRole('link', { name: 'Preparar llamada: Práctica Norte' }),
  ).toBeVisible();
  for (const switcher of switchers()) expect(switcher).toHaveValue('north');
  await waitFor(() => expect(screen.getAllByText('Gestión')).toHaveLength(2));
});
