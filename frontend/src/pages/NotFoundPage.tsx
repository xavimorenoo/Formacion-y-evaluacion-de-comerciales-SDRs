import { Link } from 'react-router';

export function NotFoundPage() {
  return (
    <main className="not-found">
      <h1>No encontramos esta página.</h1>
      <p>Puedes volver al inicio de Pein.</p>
      <Link className="button-link" to="/">
        Volver al inicio
      </Link>
    </main>
  );
}
