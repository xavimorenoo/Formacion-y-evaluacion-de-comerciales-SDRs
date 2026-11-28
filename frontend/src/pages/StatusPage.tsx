import { BackendStatus } from '../features/backend-status/BackendStatus';
import { Brand } from '../shared/ui/Brand';
import { Link } from 'react-router';

export function StatusPage() {
  return (
    <div className="page">
      <title>Pein · Estado del servicio</title>
      <header className="page-header">
        <Brand />
        <a href="/">Entrar en Pein</a>
      </header>
      <main className="main-content" id="main-content">
        <h1>Estado del servicio.</h1>
        <p className="introduction">
          Comprueba la conexión de Pein y las dependencias necesarias para trabajar.
        </p>
        <BackendStatus />
        <aside className="checkpoint-note" aria-label="Alcance de esta versión">
          <h2>Pein en tu dispositivo</h2>
          <p>Instala Pein, revisa las actualizaciones y conoce qué hacer si pierdes la conexión.</p>
          <Link to="/install">Instalar y conexión</Link>
        </aside>
      </main>
      <footer className="page-footer">Pein · Aprende a descubrir lo que importa.</footer>
    </div>
  );
}
