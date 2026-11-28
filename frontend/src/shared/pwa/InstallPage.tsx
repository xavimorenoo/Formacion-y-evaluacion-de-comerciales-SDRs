import { Download } from 'lucide-react';
import { Link } from 'react-router';
import { Brand } from '../ui/Brand';
import { usePwa } from './context';
import { reloadApplication } from './platform';

export function InstallPage() {
  const pwa = usePwa();
  return (
    <div className="page pwa-page">
      <title>Pein · Instalar y conexión</title>
      <header className="page-header">
        <Brand />
        <Link to="/">Volver a Pein</Link>
      </header>
      <main className="pwa-content" id="main-content">
        <p className="eyebrow">Pein, a tu alcance</p>
        <h1>Tu espacio, también como aplicación.</h1>
        <p>
          Instala Pein para abrirlo desde tu pantalla de inicio o escritorio. Las prácticas y los
          datos de tu organización necesitan conexión.
        </p>
        <section className="pwa-card" aria-labelledby="install-title">
          <Download aria-hidden="true" size={28} />
          <h2 id="install-title">Instalar en este dispositivo</h2>
          <p role="status">
            {pwa.installed
              ? 'Pein está abierto como aplicación independiente.'
              : pwa.canInstall
                ? 'El navegador permite instalar Pein.'
                : 'Puedes usar la instalación del menú de tu navegador cuando esté disponible.'}
          </p>
          {pwa.canInstall ? (
            <button type="button" disabled={pwa.installing} onClick={() => void pwa.install()}>
              Instalar Pein
            </button>
          ) : null}
          {pwa.installError ? <p role="alert">{pwa.installError}</p> : null}
          {!window.isSecureContext ? (
            <p>
              Para instalar y preparar el acceso sin conexión, abre Pein desde una dirección HTTPS.
            </p>
          ) : null}
          <div className="pwa-guide-grid">
            <div>
              <h3>iPhone y iPad</h3>
              <p>
                Abre Pein en Safari. En el menú de la página, pulsa Compartir y Añadir a la pantalla
                de inicio. Si aparece, activa Abrir como app web y confirma Añadir.
              </p>
            </div>
            <div>
              <h3>Android</h3>
              <p>
                En Chrome o Edge, pulsa Instalar Pein si aparece arriba. También puedes abrir el
                menú del navegador y buscar Instalar aplicación o Añadir a pantalla de inicio.
              </p>
            </div>
            <div>
              <h3>Ordenador</h3>
              <p>
                En Chrome o Edge, utiliza el botón de instalación de la barra de direcciones o el
                menú del navegador. Si no ofrece instalación, puedes seguir trabajando en una
                pestaña.
              </p>
            </div>
          </div>
        </section>
        <section className="pwa-card" aria-labelledby="updates-title">
          <h2 id="updates-title">Actualizaciones a tu ritmo</h2>
          <p>
            Guarda los borradores y termina tus llamadas antes de actualizar. La recarga cierra la
            sesión de esta pestaña. Las otras pestañas no se recargan automáticamente.
          </p>
          {pwa.updateAvailable ? (
            <button
              type="button"
              disabled={!pwa.online || pwa.updating}
              onClick={() => void pwa.update()}
            >
              {pwa.updating ? 'Preparando…' : 'Aplicar actualización'}
            </button>
          ) : (
            <button
              type="button"
              disabled={!pwa.online || pwa.checking || !pwa.canCheck}
              onClick={() => void pwa.check()}
            >
              {pwa.checking ? 'Buscando…' : 'Buscar actualizaciones'}
            </button>
          )}
          {pwa.activated ? (
            <p>La nueva versión está preparada. Puedes recargar cuando hayas terminado.</p>
          ) : null}
          {pwa.updateError ? <p role="alert">{pwa.updateError}</p> : null}
          {pwa.registrationError ? (
            <p role="alert">
              No se ha podido preparar el acceso sin conexión. Puedes seguir usando la web y{' '}
              <button className="quiet-link" type="button" onClick={reloadApplication}>
                recargar para reintentarlo
              </button>
              .
            </p>
          ) : null}
        </section>
        <section className="pwa-card" aria-labelledby="connection-title">
          <h2 id="connection-title">Cuando no hay conexión</h2>
          <p>
            La caché conserva únicamente la estructura pública y los recursos de la aplicación. No
            permite iniciar llamadas ni consultar informes sin red. Una desconexión no envía
            acciones pendientes automáticamente.
          </p>
          <Link to="/offline">Ver ayuda sin conexión</Link>
        </section>
      </main>
      <footer className="page-footer">Pein · Aprende a descubrir lo que importa.</footer>
    </div>
  );
}
