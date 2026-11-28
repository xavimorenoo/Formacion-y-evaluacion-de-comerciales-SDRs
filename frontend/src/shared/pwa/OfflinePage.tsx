import { WifiOff } from 'lucide-react';
import { Link } from 'react-router';
import { Brand } from '../ui/Brand';
import { usePwa } from './context';
import { reloadApplication } from './platform';

export function OfflinePage() {
  const { online } = usePwa();
  return (
    <div className="page pwa-page">
      <title>Pein · Sin conexión</title>
      <header className="page-header">
        <Brand />
        <Link to="/install">Instalar Pein</Link>
      </header>
      <main className="pwa-content" id="main-content">
        <span className="pwa-page-icon">
          <WifiOff aria-hidden="true" size={32} />
        </span>
        <p className="eyebrow">Tu espacio sigue aquí</p>
        <h1>Necesitas conexión para continuar.</h1>
        <p>
          Pein puede abrir esta pantalla sin red. Iniciar sesión, practicar y consultar los datos de
          tu equipo requieren conexión.
        </p>
        <p>
          No se guardan conversaciones, informes ni credenciales en la caché de la aplicación. Las
          acciones que fallen sin red no se envían automáticamente al volver.
        </p>
        <p role="status">
          {online
            ? 'El dispositivo indica que hay red. Ya puedes volver a intentarlo.'
            : 'El dispositivo indica que no hay conexión.'}
        </p>
        <button className="button-link" type="button" onClick={reloadApplication}>
          Volver a intentar
        </button>
        <p className="muted">
          Comprueba Wi-Fi o datos móviles y vuelve a abrir Pein. Después de recargar tendrás que
          iniciar sesión.
        </p>
      </main>
    </div>
  );
}
