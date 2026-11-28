import { Link } from 'react-router';
import { date, type Dashboard } from './types';

export function AssignedScenarios({
  assignments,
  asOf,
}: {
  assignments: Dashboard['assignments'];
  asOf: number;
}) {
  return (
    <section className="dashboard-panel" aria-labelledby="assignments-title">
      <div className="dashboard-panel-heading">
        <div>
          <h2 id="assignments-title">Mis asignaciones</h2>
          <p>Prácticas asignadas a tu cuenta · independientes de los filtros del histórico.</p>
        </div>
      </div>
      {assignments.length ? (
        <ul className="dashboard-assignments">
          {assignments.map((item) => {
            const complete = item.completed_attempts > 0;
            const overdue = !complete && item.due_at && Date.parse(item.due_at) < asOf;
            return (
              <li key={item.id}>
                <div>
                  <h3>{item.scenario_title}</h3>
                  <p>
                    Versión {item.version_number}
                    {item.due_at
                      ? ` · Fecha límite: ${date(item.due_at)} UTC`
                      : ' · Sin fecha límite'}
                  </p>
                  <span>
                    {complete
                      ? `Completada · ${item.completed_attempts} intentos`
                      : overdue
                        ? 'Pendiente · plazo vencido'
                        : 'Pendiente'}
                  </span>
                  <Link to={`/app/benchmarks/${item.scenario_version_id}`}>
                    Ver progreso de esta versión
                  </Link>
                </div>
                {item.available ? (
                  <Link
                    className="quiet-link"
                    to={`/app/training/${item.scenario_id}?version=${item.scenario_version_id}`}
                  >
                    {complete ? 'Volver a practicar' : 'Preparar llamada'} →
                  </Link>
                ) : (
                  <span>Escenario archivado</span>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p>Aún no tienes escenarios asignados. Puedes practicar con el catálogo disponible.</p>
      )}
      <Link className="quiet-link" to="/app/training">
        Explorar entrenamiento →
      </Link>
    </section>
  );
}
