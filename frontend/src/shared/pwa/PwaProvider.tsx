import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useRegisterSW } from 'virtual:pwa-register/react';
import { PwaContext } from './context';
import {
  confirmUpdate,
  isCallRoute,
  reloadApplication,
  useInstalled,
  useOnlineStatus,
} from './platform';

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

const UPDATE_INTERVAL = 60 * 60 * 1000;

export function PwaProvider({
  children,
  reload = reloadApplication,
  confirm = confirmUpdate,
}: {
  children: ReactNode;
  reload?: () => void;
  confirm?: () => boolean;
}) {
  const online = useOnlineStatus();
  const installed = useInstalled();
  const [prompt, setPrompt] = useState<InstallPromptEvent | null>(null);
  const consumed = useRef<InstallPromptEvent | null>(null);
  const [installing, setInstalling] = useState(false);
  const [installError, setInstallError] = useState('');
  const [registration, setRegistration] = useState<ServiceWorkerRegistration>();
  const [registrationError, setRegistrationError] = useState(false);
  const [activated, setActivated] = useState(false);
  const [updating, setUpdating] = useState(false);
  const [checking, setChecking] = useState(false);
  const [updateError, setUpdateError] = useState('');
  const consentPath = useRef<string | null>(null);
  const consentExpiresAt = useRef(0);
  const busy = useRef(false);
  const {
    offlineReady: [offlineReady, setOfflineReady],
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    // Another tab can activate the worker. Only this tab's explicit consent may reload it.
    onNeedReload() {},
    onRegisteredSW(_url, value) {
      setRegistration(value);
    },
    onRegisterError() {
      setRegistrationError(true);
    },
  });

  useEffect(() => {
    const capture = (event: Event) => {
      event.preventDefault();
      setInstallError('');
      setPrompt(event as InstallPromptEvent);
    };
    const clear = () => setPrompt(null);
    window.addEventListener('beforeinstallprompt', capture);
    window.addEventListener('appinstalled', clear);
    return () => {
      window.removeEventListener('beforeinstallprompt', capture);
      window.removeEventListener('appinstalled', clear);
    };
  }, []);

  useEffect(() => {
    if (!registration) return;
    const workers = new Set<ServiceWorker>();
    const detectWaiting = () => {
      if (registration.waiting && navigator.serviceWorker.controller) setNeedRefresh(true);
    };
    const watch = () => {
      const worker = registration.installing;
      if (!worker) return;
      workers.add(worker);
      worker.addEventListener('statechange', detectWaiting);
    };
    detectWaiting();
    watch();
    registration.addEventListener('updatefound', watch);
    return () => {
      registration.removeEventListener('updatefound', watch);
      workers.forEach((worker) => worker.removeEventListener('statechange', detectWaiting));
    };
  }, [registration, setNeedRefresh]);

  useEffect(() => {
    if (!('serviceWorker' in navigator)) return;
    let controlled = Boolean(navigator.serviceWorker.controller);
    const changed = () => {
      if (controlled) {
        const consent = consentPath.current;
        consentPath.current = null;
        setActivated(true);
        setUpdating(false);
        busy.current = false;
        if (
          consent === window.location.href &&
          Date.now() <= consentExpiresAt.current &&
          !isCallRoute(window.location.pathname) &&
          navigator.onLine
        ) {
          reload();
        }
      }
      controlled = true;
    };
    navigator.serviceWorker.addEventListener('controllerchange', changed);
    return () => navigator.serviceWorker.removeEventListener('controllerchange', changed);
  }, [reload]);

  const check = useCallback(async () => {
    if (!registration || !navigator.onLine || registration.installing) return;
    setChecking(true);
    setUpdateError('');
    try {
      await registration.update();
    } catch {
      setUpdateError(
        'No se ha podido buscar una versión. Comprueba la conexión y vuelve a intentarlo.',
      );
    } finally {
      setChecking(false);
    }
  }, [registration]);

  useEffect(() => {
    let lastCheck = Date.now();
    const periodic = () => {
      if (document.visibilityState !== 'visible' || Date.now() - lastCheck < UPDATE_INTERVAL)
        return;
      lastCheck = Date.now();
      void check();
    };
    const interval = window.setInterval(periodic, UPDATE_INTERVAL);
    window.addEventListener('online', periodic);
    document.addEventListener('visibilitychange', periodic);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener('online', periodic);
      document.removeEventListener('visibilitychange', periodic);
    };
  }, [check]);

  useEffect(() => {
    if (!updating) return;
    const timer = window.setTimeout(() => {
      consentPath.current = null;
      busy.current = false;
      setUpdating(false);
      setUpdateError('La actualización todavía no está lista. Puedes volver a intentarlo.');
    }, 15_000);
    return () => window.clearTimeout(timer);
  }, [updating]);

  useEffect(() => {
    if (!offlineReady) return;
    const timer = window.setTimeout(() => setOfflineReady(false), 6_000);
    return () => window.clearTimeout(timer);
  }, [offlineReady, setOfflineReady]);

  async function install() {
    if (!prompt || consumed.current === prompt || installed) return;
    consumed.current = prompt;
    setPrompt(null);
    setInstalling(true);
    setInstallError('');
    try {
      await prompt.prompt();
      await prompt.userChoice;
    } catch {
      setInstallError('No se ha podido abrir la instalación. Utiliza el menú de tu navegador.');
    } finally {
      setInstalling(false);
    }
  }

  async function update() {
    if (busy.current || !navigator.onLine || isCallRoute(window.location.pathname)) return;
    if (!confirm()) return;
    setUpdateError('');
    if (activated) {
      reload();
      return;
    }
    if (!registration?.waiting) {
      setUpdateError('Busca la actualización de nuevo antes de aplicarla.');
      return;
    }
    busy.current = true;
    consentPath.current = window.location.href;
    consentExpiresAt.current = Date.now() + 15_000;
    setUpdating(true);
    try {
      await updateServiceWorker(true);
    } catch {
      consentPath.current = null;
      busy.current = false;
      setUpdating(false);
      setUpdateError('No se ha podido aplicar la actualización. Vuelve a intentarlo.');
    }
  }

  return (
    <PwaContext.Provider
      value={{
        online,
        installed,
        canInstall: Boolean(prompt) && !installed,
        installing,
        installError,
        install,
        offlineReady,
        dismissOffline: () => setOfflineReady(false),
        updateAvailable: needRefresh || activated,
        activated,
        updating,
        checking,
        canCheck: Boolean(registration),
        updateError,
        registrationError,
        update,
        check,
      }}
    >
      {children}
    </PwaContext.Provider>
  );
}
