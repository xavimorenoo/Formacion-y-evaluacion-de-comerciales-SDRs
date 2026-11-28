import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { LoginPage } from './LoginPage';

const auth = vi.hoisted(() => ({ signUp: vi.fn(), signInWithPassword: vi.fn() }));
const routing = vi.hoisted(() => ({ session: null as unknown }));
vi.mock('./context', () => ({ useAuth: () => ({ client: { auth }, session: routing.session }) }));

describe('Access forms', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routing.session = null;
  });
  it('explains email confirmation after registration', async () => {
    auth.signUp.mockResolvedValue({ data: { session: null }, error: null });
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole('button', { name: 'Crear una cuenta' }));
    await user.type(screen.getByLabelText('Correo electrónico'), 'person@example.test');
    await user.type(screen.getByLabelText('Contraseña'), 'a-long-test-password');
    await user.click(screen.getByRole('button', { name: /^Crear cuenta$/ }));
    expect(await screen.findByRole('status')).toHaveTextContent('Revisa tu correo');
    expect(screen.getByLabelText('Contraseña')).toHaveValue('');
  });
  it('does not expose provider diagnostics or distinguish unknown accounts', async () => {
    auth.signInWithPassword.mockResolvedValue({
      data: { session: null },
      error: { message: 'private provider diagnostics' },
    });
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );
    await user.type(screen.getByLabelText('Correo electrónico'), 'unknown@example.test');
    await user.type(screen.getByLabelText('Contraseña'), 'invalid-password');
    await user.click(screen.getByRole('button', { name: /^Entrar$/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido entrar');
    expect(screen.queryByText('private provider diagnostics')).not.toBeInTheDocument();
  });
  it.each([
    [
      '/replay/11111111-1111-1111-1111-111111111111/22222222-2222-2222-2222-222222222222?turn=33333333-3333-3333-3333-333333333333',
      'Replay compartido',
    ],
    ['https://example.invalid/replay/private', 'Inicio de Pein'],
  ])('returns only to an internal replay after login: %s', async (target, expected) => {
    routing.session = {};
    render(
      <MemoryRouter initialEntries={[{ pathname: '/login', state: { replayReturnTo: target } }]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/app" element={<h1>Inicio de Pein</h1>} />
          <Route path="/replay/:org/:id" element={<h1>Replay compartido</h1>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole('heading', { name: expected })).toBeVisible();
  });
});
