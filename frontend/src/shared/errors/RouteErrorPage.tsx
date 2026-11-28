import { isRouteErrorResponse, Link, useRouteError } from 'react-router';
import { Brand } from '../ui/Brand';

export function RouteErrorPage() {
  const error = useRouteError();
  const notFound = isRouteErrorResponse(error) && error.status === 404;
  return (
    <div className="fatal-error">
      <Brand />
      <main>
        <h1>{notFound ? 'No encontramos esta página.' : 'No hemos podido abrir esta pantalla.'}</h1>
        <p>
          {notFound
            ? 'Comprueba la dirección o vuelve a tu espacio.'
            : 'Vuelve a intentarlo desde el inicio de la aplicación.'}
        </p>
        <Link className="button-link" to="/">
          Volver al inicio
        </Link>
      </main>
    </div>
  );
}
