import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { RegisterSWOptions } from 'vite-plugin-pwa/types';
import { PwaProvider } from './PwaProvider';
import { PwaPrompt } from './PwaPrompt';
import { InstallPage } from './InstallPage';
import { usePwa } from './context';

const harness = vi.hoisted(() => ({
  options: {} as RegisterSWOptions,
  update: vi.fn<() => Promise<void>>(),
}));
vi.mock('virtual:pwa-register/react', async () => {
  const { useState } = await import('react');
  return {
    useRegisterSW: (options: RegisterSWOptions) => {
      useState(() => {
        harness.options = options;
        return 0;
      });
      return {
        needRefresh: useState(false),
        offlineReady: useState(false),
        updateServiceWorker: harness.update,
      };
    },
  };
});

let container: ServiceWorkerContainer;
let registration: ServiceWorkerRegistration;
const reload = vi.fn();
const confirm = vi.fn(() => true);

beforeEach(() => {
  harness.update.mockReset().mockResolvedValue();
  reload.mockReset();
  confirm.mockReset().mockReturnValue(true);
  window.history.replaceState(null, '', '/install');
  container = Object.assign(new EventTarget(), { controller: {} }) as ServiceWorkerContainer;
  registration = Object.assign(new EventTarget(), {
    waiting: {},
    installing: null,
    update: vi.fn(),
  }) as unknown as ServiceWorkerRegistration;
  vi.mocked(registration.update).mockResolvedValue(registration);
  const testNavigator = Object.create(navigator) as Navigator;
  Object.defineProperties(testNavigator, {
    onLine: { value: true, configurable: true },
    serviceWorker: { value: container, configurable: true },
  });
  vi.stubGlobal('navigator', testNavigator);
  vi.stubGlobal('matchMedia', () => Object.assign(new EventTarget(), { matches: false }));
});

afterEach(() => vi.useRealTimers());

function Controls() {
  const pwa = usePwa();
  return (
    <>
      <button onClick={() => void pwa.update()}>Request update</button>
      <button onClick={() => void pwa.install()}>Request install</button>
      <button onClick={() => void pwa.check()}>Request check</button>
      <output>{pwa.installError || pwa.updateError}</output>
    </>
  );
}

function mount(path = '/install') {
  window.history.replaceState(null, '', path);
  render(
    <MemoryRouter initialEntries={[path]}>
      <PwaProvider reload={reload} confirm={confirm}>
        <Controls />
        <InstallPage />
        <PwaPrompt />
      </PwaProvider>
    </MemoryRouter>,
  );
  act(() => harness.options.onRegisteredSW?.('/sw.js', registration));
}

it('consumes an install prompt once, including repeated clicks', async () => {
  mount();
  const prompt = vi.fn(async () => {});
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
    prompt,
    userChoice: Promise.resolve({ outcome: 'dismissed' }),
  });
  fireEvent(window, event);
  expect(event.defaultPrevented).toBe(true);
  expect(screen.getByRole('button', { name: 'Instalar Pein' })).toBeVisible();
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Request install' }));
    fireEvent.click(screen.getByRole('button', { name: 'Request install' }));
  });
  expect(prompt).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole('button', { name: 'Instalar Pein' })).not.toBeInTheDocument();
});

it('handles install rejection without exposing browser diagnostics', async () => {
  mount();
  fireEvent(
    window,
    Object.assign(new Event('beforeinstallprompt'), {
      prompt: vi.fn().mockRejectedValue(new Error('private diagnostic')),
      userChoice: Promise.resolve({ outcome: 'dismissed' }),
    }),
  );
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request install' })));
  expect(screen.getByRole('alert')).toHaveTextContent('Utiliza el menú de tu navegador');
  expect(screen.queryByText(/private diagnostic/)).not.toBeInTheDocument();
});

it('requires confirmation before activating and reloading a waiting worker', async () => {
  mount();
  confirm.mockReturnValue(false);
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
  expect(harness.update).not.toHaveBeenCalled();
  confirm.mockReturnValue(true);
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
  expect(harness.update).toHaveBeenCalledTimes(1);
  expect(reload).not.toHaveBeenCalled();
  act(() => container.dispatchEvent(new Event('controllerchange')));
  expect(reload).toHaveBeenCalledTimes(1);
});

it('never reloads a tab when another tab activates the worker', () => {
  mount();
  act(() => {
    harness.options.onNeedReload?.();
    container.dispatchEvent(new Event('controllerchange'));
  });
  expect(reload).not.toHaveBeenCalled();
  expect(screen.getByText(/La nueva versión está preparada/)).toBeVisible();
});

it.each(['/simulation/org/sim', '/candidate-call/org/assessment/sim'])(
  'defers prompts and activation on a live call route: %s',
  async (path) => {
    mount(path);
    expect(
      screen.queryByRole('complementary', { name: 'Estado de la aplicación' }),
    ).not.toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
    expect(confirm).not.toHaveBeenCalled();
    expect(harness.update).not.toHaveBeenCalled();
  },
);

it('consumes consent if navigation changes while activation is pending', async () => {
  mount();
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
  window.history.replaceState(null, '', '/candidate-call/org/a/sim');
  act(() => container.dispatchEvent(new Event('controllerchange')));
  expect(reload).not.toHaveBeenCalled();
  window.history.replaceState(null, '', '/install');
  act(() => container.dispatchEvent(new Event('controllerchange')));
  expect(reload).not.toHaveBeenCalled();
});

it('expires consent when activation stalls, preventing a delayed reload', async () => {
  vi.useFakeTimers();
  mount();
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
  act(() => vi.advanceTimersByTime(15_000));
  expect(screen.getByRole('alert')).toHaveTextContent('todavía no está lista');
  act(() => container.dispatchEvent(new Event('controllerchange')));
  expect(reload).not.toHaveBeenCalled();
});

it('does not activate while offline and gives bounded update lookup errors', async () => {
  mount();
  Object.defineProperty(navigator, 'onLine', { value: false, configurable: true });
  fireEvent(window, new Event('offline'));
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
  expect(harness.update).not.toHaveBeenCalled();
  Object.defineProperty(navigator, 'onLine', { value: true, configurable: true });
  fireEvent(window, new Event('online'));
  vi.mocked(registration.update).mockRejectedValue(new Error('private diagnostic'));
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request check' })));
  expect(screen.getByRole('alert')).toHaveTextContent('No se ha podido buscar una versión');
  expect(screen.queryByText(/private diagnostic/)).not.toBeInTheDocument();
});

it('expires consent by wall clock even when a suspended tab delays its timeout', async () => {
  vi.useFakeTimers();
  mount();
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Request update' })));
  vi.setSystemTime(Date.now() + 16_000);
  act(() => container.dispatchEvent(new Event('controllerchange')));
  expect(reload).not.toHaveBeenCalled();
});

it('checks hourly only while visible and online', async () => {
  vi.useFakeTimers();
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible');
  mount();
  await act(async () => vi.advanceTimersByTime(59 * 60 * 1000));
  expect(registration.update).not.toHaveBeenCalled();
  await act(async () => vi.advanceTimersByTime(60 * 1000));
  expect(registration.update).toHaveBeenCalledTimes(1);
  Object.defineProperty(navigator, 'onLine', { value: false, configurable: true });
  await act(async () => vi.advanceTimersByTime(60 * 60 * 1000));
  expect(registration.update).toHaveBeenCalledTimes(1);
});

it('shows a recoverable registration failure while keeping installation help usable', () => {
  mount();
  act(() => harness.options.onRegisterError?.(new Error('private diagnostic')));
  expect(screen.getByRole('alert')).toHaveTextContent(
    'No se ha podido preparar el acceso sin conexión',
  );
  expect(screen.getByRole('heading', { name: 'iPhone y iPad' })).toBeVisible();
  expect(screen.queryByText(/private diagnostic/)).not.toBeInTheDocument();
});
