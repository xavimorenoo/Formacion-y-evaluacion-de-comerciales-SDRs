import { useBackendStatus } from './use-backend-status';

export function BackendStatus() {
  const query = useBackendStatus();
  const isReady = !query.isError && query.data?.status === 'ready';
  const title = query.isFetching
    ? 'Comprobando conexión…'
    : query.isError
      ? 'No se puede conectar con el backend'
      : isReady
        ? 'Backend conectado'
        : 'El backend todavía no está preparado';
  const description = query.isError
    ? 'Comprueba que FastAPI está en ejecución y vuelve a intentarlo.'
    : isReady
      ? 'FastAPI responde y sus dependencias configuradas están disponibles.'
      : query.isFetching
        ? 'Estamos consultando el estado real de la aplicación.'
        : 'El proceso responde, pero alguna comprobación no está lista.';

  return (
    <section className="connection-panel" aria-labelledby="connection-title">
      <div
        className={`connection-status ${isReady ? 'is-ready' : query.isError ? 'is-error' : ''}`}
        role="status"
        aria-live="polite"
        aria-busy={query.isFetching}
      >
        <span className="status-indicator" aria-hidden="true" />
        <div>
          <h2 id="connection-title">{title}</h2>
          <p>{description}</p>
        </div>
      </div>
      <div className="connection-actions">
        <button type="button" disabled={query.isFetching} onClick={() => void query.refetch()}>
          {query.isFetching ? 'Comprobando…' : 'Volver a comprobar'}
        </button>
        {query.dataUpdatedAt > 0 && !query.isError && !query.isFetching ? (
          <p className="last-checked">
            Última comprobación:{' '}
            <time dateTime={new Date(query.dataUpdatedAt).toISOString()}>
              {new Intl.DateTimeFormat('es-ES', { timeStyle: 'medium' }).format(
                query.dataUpdatedAt,
              )}
            </time>
          </p>
        ) : null}
      </div>
    </section>
  );
}
