import { useSyncExternalStore } from 'react';

export function isCallRoute(path: string): boolean {
  return /^\/(?:simulation|candidate-call)(?:\/|$)/.test(path);
}

function subscribeNetwork(listener: () => void) {
  window.addEventListener('online', listener);
  window.addEventListener('offline', listener);
  return () => {
    window.removeEventListener('online', listener);
    window.removeEventListener('offline', listener);
  };
}

export function useOnlineStatus() {
  return useSyncExternalStore(subscribeNetwork, () => navigator.onLine);
}

function installed() {
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

function subscribeInstalled(listener: () => void) {
  const query = window.matchMedia('(display-mode: standalone)');
  query.addEventListener('change', listener);
  window.addEventListener('appinstalled', listener);
  return () => {
    query.removeEventListener('change', listener);
    window.removeEventListener('appinstalled', listener);
  };
}

export function useInstalled() {
  return useSyncExternalStore(subscribeInstalled, installed);
}

export function reloadApplication() {
  window.location.reload();
}

export function confirmUpdate() {
  return window.confirm(
    'Pein va a recargarse. Guarda tus cambios y termina las llamadas de esta pestaña. Tendrás que iniciar sesión de nuevo. ¿Aplicar la actualización?',
  );
}
