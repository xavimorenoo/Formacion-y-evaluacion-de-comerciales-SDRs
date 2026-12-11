import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { expect, it, vi } from 'vitest';
import { trainingKeys } from '../../features/simulations/api';
import { TrainingPage } from '../../features/simulations/TrainingPage';
import { accountQueryKey } from '../../features/workspace/context';
import { AppShell } from './AppShell';

const profile = { display_name: 'Ana' };
const organizations = [
  { id: 'north', name: 'Norte' },
  { id: 'south', name: 'Sur' },
];
const responses: Record<string, unknown> = {
  '/me': profile,
  '/organizations': organizations,
};
for (const { id, name } of organizations) {
  const north = id === 'north';
  responses[`/organizations/${id}`] = { permissions: north ? ['scenario.manage'] : [] };
  responses[`/organizations/${id}/training`] = {
    scenarios: [
      {
        scenario_id: north ? 'first' : 'second',
        title: `Práctica ${name}`,
        company_name: name,
        prospect_role: 'Responsable comercial',
        sector: north ? 'Logística' : 'Educación',
        difficulty: 'EASY',
      },
    ],
  };
}

vi.mock('../../features/auth/context', () => ({
  useAuth: () => ({ client: {}, session: { user: { id: 'rep' } } }),
}));

vi.mock('../../features/simulations/BriefingPage', () => ({
  BriefingPage: ({ organizationId }: { organizationId: string }) => <p>{organizationId}</p>,
}));

vi.mock('../../shared/api/client', () => ({
  apiRequest: vi.fn(async (_client, path: string) => {
    if (Object.hasOwn(responses, path)) return responses[path];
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
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(accountQueryKey('rep'), { profile, organizations });
  for (const { id } of organizations) {
    client.setQueryData(['organization', 'rep', id], responses[`/organizations/${id}`]);
    client.setQueryData(
      trainingKeys.catalog('rep', id),
      responses[`/organizations/${id}/training`],
    );
  }
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );

  const switchers = () => screen.getAllByRole('combobox', { name: 'Organización activa' });
  const sector = () => screen.getByRole('combobox', { name: 'Sector' });
  const firstPractice = screen.getByRole('link', {
    name: 'Preparar llamada: Práctica Norte',
  });
  expect(firstPractice).toBeVisible();
  expect(screen.getAllByText('Gestión')).toHaveLength(2);
  await user.selectOptions(sector(), 'Logística');
  await user.click(firstPractice);

  await user.selectOptions(switchers()[0]!, 'south');
  expect(screen.getByRole('link', { name: 'Preparar llamada: Práctica Sur' })).toBeVisible();
  expect(sector()).toHaveValue('');
  expect(screen.queryAllByText('Gestión')).toHaveLength(0);

  await act(() => router.navigate(-1));
  expect(screen.getByRole('link', { name: 'Preparar llamada: Práctica Norte' })).toBeVisible();
  for (const switcher of switchers()) expect(switcher).toHaveValue('north');
  expect(screen.getAllByText('Gestión')).toHaveLength(2);
});
