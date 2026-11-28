import { Link } from 'react-router';
import { criterionLabels, score, semanticLabels } from '../reports/types';
import { date, type Performance } from './types';

const spinLabels: Record<string, string> = {
  SITUATION: 'Situación',
  PROBLEM: 'Problema',
  IMPLICATION: 'Implicación',
  NEED_PAYOFF: 'Need-payoff',
};

export function PerformanceReview({
  series,
  organization,
  reportLink,
}: {
  series: Performance;
  organization: string;
  reportLink?: (simulation: string) => string;
}) {
  const report = reportLink ?? ((id: string) => `/report/${organization}/${id}`);
  const points = series.trend.map((item, index) => ({
    ...item,
    x: series.trend.length === 1 ? 300 : 25 + (index * 550) / (series.trend.length - 1),
    y: 180 - item.overall * 1.5,
  }));
  return (
    <section
      className="dashboard-panel"
      aria-label={series.assisted ? 'Progreso asistido' : 'Progreso sin asistencia'}
    >
      <div className="dashboard-panel-heading">
        <div>
          <h2>{series.assisted ? 'Práctica asistida' : 'Sin asistencia'}</h2>
          <p>
            {semanticLabels[series.semantic_status] ?? series.semantic_status} · Rúbrica{' '}
            {series.rubric_version}
          </p>
          {series.provider ? (
            <p>
              {series.provider}
              {series.model ? ` · ${series.model}` : ''}
            </p>
          ) : null}
        </div>
        <div className="dashboard-average">
          <strong>{score(series.mean_overall)}</strong>
          <span>media / 100 · {series.evaluated_attempts} evaluadas</span>
        </div>
      </div>
      <div className="dashboard-performance-grid">
        <section>
          <h3>Evolución de puntuación</h3>
          <p>
            Cada punto representa una llamada evaluada. El eje horizontal sigue el orden de los
            intentos.
          </p>
          <svg
            className="dashboard-trend"
            viewBox="0 0 600 210"
            role="img"
            aria-label="Tendencia de puntuaciones de 0 a 100"
          >
            {[0, 50, 100].map((value) => (
              <g key={value}>
                <line
                  x1="25"
                  x2="580"
                  y1={180 - value * 1.5}
                  y2={180 - value * 1.5}
                  className="dashboard-grid-line"
                />
                <text x="0" y={184 - value * 1.5}>
                  {value}
                </text>
              </g>
            ))}
            <polyline
              points={points.map((point) => `${point.x},${point.y}`).join(' ')}
              fill="none"
            />
            {points.map((point) => (
              <circle cx={point.x} cy={point.y} r="3" key={point.simulation_id} />
            ))}
          </svg>
          <details>
            <summary>Consultar valores y abrir informes</summary>
            <p>Últimos {Math.min(series.trend.length, 20)} intentos de esta serie.</p>
            <ul className="dashboard-trend-values">
              {series.trend
                .slice(-20)
                .reverse()
                .map((item) => (
                  <li key={item.simulation_id}>
                    <Link to={report(item.simulation_id)}>
                      {date(item.occurred_at)} · {score(item.overall)} / 100
                    </Link>
                  </li>
                ))}
            </ul>
          </details>
        </section>
        <section>
          <h3>Progreso SPIN</h3>
          <ul className="dashboard-spin">
            {series.spin.map((item) => (
              <li key={item.layer}>
                <div>
                  <strong>{spinLabels[item.layer] ?? item.layer}</strong>
                  <span>{score(item.score)} / 100</span>
                </div>
                {item.score == null ? (
                  <p>Sin hechos puntuables en esta capa.</p>
                ) : (
                  <>
                    <progress
                      value={item.score}
                      max={100}
                      aria-label={`Media ${spinLabels[item.layer] ?? item.layer}`}
                    />
                    <p>
                      {item.evaluated_attempts} intentos · primero {score(item.first_score)} →
                      último {score(item.latest_score)}
                    </p>
                  </>
                )}
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section className="dashboard-learning">
        <h3>En qué centrar la próxima práctica</h3>
        {series.spin.filter((item) => item.score != null && item.score < 60).length ? (
          <p>
            Capas con extracción media inferior a 60:{' '}
            {series.spin
              .filter((item) => item.score != null && item.score < 60)
              .map((item) => spinLabels[item.layer] ?? item.layer)
              .join(', ')}
            . Abre los informes para revisar los hechos y oportunidades concretos.
          </p>
        ) : (
          <p>No hay capas SPIN por debajo del umbral orientativo de 60.</p>
        )}
        {series.weaknesses.length ? (
          <ul>
            {series.weaknesses.map((item, index) => (
              <li key={`${item.simulation_id}-${index}`}>
                <strong>{criterionLabels[item.criterion] ?? item.criterion}</strong>
                <p>{item.explanation}</p>
                <blockquote>{item.quote}</blockquote>
                <Link to={report(item.simulation_id)}>Revisar evidencia en el informe →</Link>
              </li>
            ))}
          </ul>
        ) : (
          <p>No hay debilidades semánticas confirmadas con evidencia en esta serie.</p>
        )}
      </section>
      <section className="dashboard-comparisons">
        <h3>Comparaciones iniciales</h3>
        <p>
          Primera y última llamada con la misma versión, rúbrica, asistencia y evaluador en la
          muestra seleccionada.
        </p>
        {series.comparisons.length ? (
          <ul>
            {series.comparisons.map((item) => (
              <li key={item.scenario_version_id}>
                <div>
                  <strong>
                    {item.scenario_title} · v{item.version_number}
                  </strong>
                  <p>{item.attempts} intentos compatibles</p>
                </div>
                <span>
                  {score(item.baseline_score)} → {score(item.latest_score)} / 100
                </span>
                <strong>
                  {item.delta > 0 ? '+' : ''}
                  {score(item.delta)} puntos
                </strong>
                <div>
                  <Link to={report(item.baseline_id)}>Primer informe</Link> ·{' '}
                  <Link to={report(item.latest_id)}>Último informe</Link>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p>Necesitas dos llamadas evaluadas compatibles para mostrar una comparación.</p>
        )}
      </section>
    </section>
  );
}
