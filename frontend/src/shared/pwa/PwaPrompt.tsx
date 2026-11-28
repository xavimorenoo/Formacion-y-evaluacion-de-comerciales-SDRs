import { useState } from 'react';
import { Download, RefreshCw, WifiOff, X } from 'lucide-react';
import { useLocation } from 'react-router';
import { usePwa } from './context';
import { isCallRoute } from './platform';

export function PwaPrompt() {
  const pwa = usePwa();
  const { pathname } = useLocation();
  const [dismissedInstall, setDismissedInstall] = useState(false);
  const [dismissedUpdate, setDismissedUpdate] = useState(false);
  if (isCallRoute(pathname) || ['/install', '/offline'].includes(pathname)) return null;
  const update = pwa.updateAvailable && !dismissedUpdate;
  const install = pwa.canInstall && !dismissedInstall;
  if (pwa.online && !update && !pwa.offlineReady && !install) return null;
  const close = () => {
    if (update) setDismissedUpdate(true);
    else if (pwa.offlineReady) pwa.dismissOffline();
    else setDismissedInstall(true);
  };
  return (
    <aside className="pwa-prompt" aria-label="Estado de la aplicación" aria-live="polite">
      {!pwa.online ? (
        <WifiOff aria-hidden="true" size={20} />
      ) : update ? (
        <RefreshCw aria-hidden="true" size={20} />
      ) : (
        <Download aria-hidden="true" size={20} />
      )}
      <div>
        <strong>
          {!pwa.online
            ? 'Sin conexión'
            : update
              ? 'Nueva versión disponible'
              : pwa.offlineReady
                ? 'Estructura disponible sin conexión'
                : 'Instalar Pein'}
        </strong>
        <p>
          {!pwa.online
            ? 'Los datos pueden estar desactualizados. Recupera la red para continuar.'
            : update
              ? 'Guarda tus cambios antes de actualizar. Tu sesión se cerrará al recargar.'
              : pwa.offlineReady
                ? 'Las llamadas y los datos de tu equipo necesitan conexión.'
                : 'Abre tu espacio como una aplicación independiente.'}
        </p>
        {pwa.updateError ? <p role="alert">{pwa.updateError}</p> : null}
        {pwa.installError ? <p role="alert">{pwa.installError}</p> : null}
      </div>
      {!pwa.online ? (
        <a href="/offline" target="_blank" rel="noopener noreferrer">
          Ayuda (nueva pestaña)
        </a>
      ) : update ? (
        <button type="button" disabled={pwa.updating} onClick={() => void pwa.update()}>
          {pwa.updating ? 'Preparando…' : 'Actualizar'}
        </button>
      ) : !pwa.offlineReady ? (
        <button type="button" disabled={pwa.installing} onClick={() => void pwa.install()}>
          Instalar
        </button>
      ) : null}
      {pwa.online ? (
        <button type="button" className="icon-button" aria-label="Cerrar aviso" onClick={close}>
          <X aria-hidden="true" size={18} />
        </button>
      ) : null}
    </aside>
  );
}
