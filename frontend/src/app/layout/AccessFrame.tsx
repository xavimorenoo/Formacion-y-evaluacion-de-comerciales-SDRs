import { Link, Outlet } from 'react-router';
import { Brand } from '../../shared/ui/Brand';

export function AccessFrame() {
  return (
    <div className="page access-page">
      <header className="page-header">
        <Brand />
        <Link to="/status">Estado del servicio</Link>
      </header>
      <main className="main-content access-content">
        <Outlet />
      </main>
      <footer className="page-footer">
        <Link to="/install">Instalar Pein y ayuda de conexión</Link>
      </footer>
    </div>
  );
}
