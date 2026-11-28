import { time, type SelectTurn, type StatePoint } from './types';

export function StateChart({ points, onSelect }: { points: StatePoint[]; onSelect: SelectTurn }) {
  const last = Math.max(1, ...points.map((point) => point.turn_index));
  const x = (point: StatePoint) => 40 + (point.turn_index / last) * 620;
  const y = (value: number) => 190 - value * 1.6;
  const line = (metric: 'interest' | 'trust') =>
    points.map((point) => `${x(point)},${y(point[metric])}`).join(' ');
  return (
    <section className="report-card" aria-labelledby="state-heading">
      <h2 id="state-heading">Interés y confianza</h2>
      <p className="report-note">
        Estado del prospecto en los turnos confirmados de la rama evaluada. Escala 0–100.
      </p>
      {points.length ? (
        <>
          <div className="chart-legend">
            <span className="interest-key">Interés</span>
            <span className="trust-key">Confianza</span>
          </div>
          <svg
            className="report-state-chart"
            viewBox="0 0 700 220"
            role="img"
            aria-label="Evolución de interés y confianza por turno. Valores y navegación disponibles en la tabla."
          >
            {[0, 50, 100].map((value) => (
              <g key={value}>
                <line x1={40} x2={660} y1={y(value)} y2={y(value)} className="chart-grid" />
                <text x={4} y={y(value) + 4}>
                  {value}
                </text>
              </g>
            ))}
            <polyline points={line('interest')} className="chart-interest" />
            <polyline points={line('trust')} className="chart-trust" />
            {points.map((point) => (
              <g key={point.turn_index}>
                <circle cx={x(point)} cy={y(point.interest)} r={4} className="chart-interest-dot" />
                <circle cx={x(point)} cy={y(point.trust)} r={4} className="chart-trust-dot" />
              </g>
            ))}
            <text x={40} y={216}>
              Inicio
            </text>
            <text x={660} y={216} textAnchor="end">
              Turno {last}
            </text>
          </svg>
          <details>
            <summary>Ver valores y navegar a los turnos</summary>
            <div className="report-table-scroll">
              <table>
                <caption className="visually-hidden">Estado confirmado por turno</caption>
                <thead>
                  <tr>
                    <th>Turno</th>
                    <th>Tiempo activo</th>
                    <th>Interés</th>
                    <th>Confianza</th>
                  </tr>
                </thead>
                <tbody>
                  {points.map((point) => (
                    <tr key={point.turn_index}>
                      <td>
                        {point.turn_id ? (
                          <button
                            className="report-text-button"
                            onClick={() => onSelect({ turnId: point.turn_id! })}
                          >
                            Turno {point.turn_index}
                          </button>
                        ) : (
                          'Inicio'
                        )}
                      </td>
                      <td>{time(point.active_seconds)}</td>
                      <td>{point.interest}</td>
                      <td>{point.trust}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      ) : (
        <p>Sin estados confirmados.</p>
      )}
    </section>
  );
}
