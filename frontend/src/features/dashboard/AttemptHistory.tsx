import { History } from 'lucide-react';
import { Link } from 'react-router';
import { EmptyState } from '../../shared/ui/EmptyState';
import { score } from '../reports/types';
import { outcomeLabels } from '../simulations/types';
import { date, evaluationLabels, type Dashboard } from './types';

export function AttemptHistory({
  data,
  organization,
  paginate,
  readOnly = false,
  reportLink,
}: {
  data: Dashboard;
  organization: string;
  paginate: (page: number) => void;
  readOnly?: boolean;
  reportLink?: (simulation: string) => string;
}) {
  return (
    <section className="dashboard-panel" aria-labelledby="history-title">
      <div className="dashboard-panel-heading">
        <div>
          <h2 id="history-title">{readOnly ? 'Prácticas del SDR' : 'Mis prácticas'}</h2>
          <p>Más recientes primero · fechas UTC</p>
        </div>
        <span>{data.total_attempts} intentos</span>
      </div>
      {data.history.length ? (
        <ol className="dashboard-history">
          {data.history.map((item) => {
            const closed = item.status === 'ENDED' && !item.needs_coach_resolution;
            const target =
              closed && reportLink
                ? reportLink(item.simulation_id)
                : `/${closed ? 'report' : 'simulation'}/${organization}/${item.simulation_id}`;
            return (
              <li key={item.simulation_id}>
                <div className="dashboard-history-copy">
                  <h3>{item.scenario_title}</h3>
                  <p>
                    {date(item.started_at)} · Versión {item.version_number}
                  </p>
                  <span>
                    {item.needs_coach_resolution
                      ? 'Coach pendiente'
                      : item.status === 'ENDED'
                        ? item.outcome
                          ? outcomeLabels[item.outcome]
                          : 'Finalizada'
                        : 'En curso'}
                  </span>
                  <span>{evaluationLabels[item.evaluation_status] ?? item.evaluation_status}</span>
                  {!readOnly ? (
                    <Link to={`/app/benchmarks/${item.scenario_version_id}`}>
                      Ver evolución de esta versión
                    </Link>
                  ) : null}
                  {item.assisted != null ? (
                    <span>{item.assisted ? 'Asistida' : 'Sin asistencia'}</span>
                  ) : null}
                </div>
                <div className="dashboard-history-score">
                  <strong>{score(item.overall)}</strong>
                  <small>Puntuación / 100</small>
                </div>
                {readOnly && !closed ? (
                  <span className="muted">Informe disponible al finalizar</span>
                ) : (
                  <Link className="quiet-link" to={target}>
                    {closed ? 'Ver informe' : 'Retomar llamada'} →
                  </Link>
                )}
              </li>
            );
          })}
        </ol>
      ) : (
        <EmptyState
          icon={History}
          title="Sin prácticas en este intervalo"
          description={
            readOnly
              ? 'Ajusta los filtros para revisar otros intentos del SDR.'
              : 'Ajusta los filtros o inicia una llamada desde Entrenamiento.'
          }
        />
      )}
      <nav className="dashboard-pagination" aria-label="Páginas del historial">
        <button
          className="secondary-button"
          disabled={data.page <= 1}
          onClick={() => paginate(data.page - 1)}
        >
          Anterior
        </button>
        <span>
          Página {data.page} de {Math.max(1, Math.ceil(data.total_attempts / data.page_size))}
        </span>
        <button
          className="secondary-button"
          disabled={data.page * data.page_size >= data.total_attempts}
          onClick={() => paginate(data.page + 1)}
        >
          Siguiente
        </button>
      </nav>
    </section>
  );
}
