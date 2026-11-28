import { Link } from 'react-router';
import { criterionLabels, score, semanticLabels } from '../reports/types';
import { teamReportUrl, type Team, type TeamSeries } from './types';

const spinLabels: Record<string, string> = {
  SITUATION: 'Situación',
  PROBLEM: 'Problema',
  IMPLICATION: 'Implicación',
  NEED_PAYOFF: 'Need-payoff',
};

export function CohortLabel({
  series,
}: {
  series: Pick<
    TeamSeries,
    'assisted' | 'rubric_version' | 'semantic_status' | 'provider' | 'model'
  >;
}) {
  return (
    <p className="team-cohort">
      {series.assisted ? 'Práctica asistida' : 'Sin asistencia'} · Rúbrica {series.rubric_version}
      <br />
      {semanticLabels[series.semantic_status] ?? series.semantic_status}
      {series.provider ? ` · ${series.provider}${series.model ? ` / ${series.model}` : ''}` : ''}
    </p>
  );
}

export function TeamInsights({
  data,
  organization,
  detailSearch,
}: {
  data: Team;
  organization: string;
  detailSearch: string;
}) {
  return (
    <>
      <section className="dashboard-panel" aria-labelledby="team-spin-title">
        <h2 id="team-spin-title">SPIN de tu equipo</h2>
        <p className="dashboard-method">
          Medias por intento evaluado en la muestra. Cada capa cuenta sólo valores no nulos.
        </p>
        {data.series.length ? (
          data.series.map((series, index) => (
            <section className="team-cohort-section" key={index}>
              <CohortLabel series={series} />
              <p>
                <strong>{score(series.mean_overall)} / 100</strong> · {series.evaluated_attempts}{' '}
                evaluadas · {series.participants} SDRs
              </p>
              <ul className="dashboard-spin team-spin-grid">
                {series.spin.map((item) => (
                  <li key={item.layer}>
                    <div>
                      <strong>{spinLabels[item.layer]}</strong>
                      <span>{score(item.score)} / 100</span>
                    </div>
                    {item.score == null ? (
                      <p>Sin datos puntuables.</p>
                    ) : (
                      <>
                        <progress
                          max={100}
                          value={item.score}
                          aria-label={`Media de equipo ${spinLabels[item.layer]}`}
                        />
                        <p>
                          {item.evaluated_attempts} intentos · {item.participants} SDRs
                        </p>
                      </>
                    )}
                  </li>
                ))}
              </ul>
              <h3>Debilidades comunes con evidencia</h3>
              {series.common_weaknesses.length ? (
                series.common_weaknesses.map((item) => (
                  <div className="team-weakness" key={item.criterion}>
                    <h4>{criterionLabels[item.criterion] ?? item.criterion}</h4>
                    <p>
                      {item.participants} SDRs · {item.attempts} llamadas con evidencia aceptada
                    </p>
                    {item.examples.map((example) => (
                      <blockquote key={`${example.member.id}-${example.simulation_id}`}>
                        <p>«{example.quote}»</p>
                        <p>{example.explanation}</p>
                        <Link
                          to={teamReportUrl(organization, example.member.id, example.simulation_id)}
                        >
                          Revisar evidencia de {example.member.display_name} →
                        </Link>
                      </blockquote>
                    ))}
                  </div>
                ))
              ) : (
                <p className="dashboard-method">
                  No hay una debilidad semántica confirmada en dos o más personas de esta serie.
                </p>
              )}
            </section>
          ))
        ) : (
          <p>Aún no hay evaluaciones completadas para este equipo y estos filtros.</p>
        )}
      </section>
      <section className="dashboard-panel" aria-labelledby="team-comparisons-title">
        <h2 id="team-comparisons-title">Comparaciones compatibles</h2>
        <p className="dashboard-method">
          Misma versión, rúbrica, asistencia y evaluador. Medias por SDR en la muestra; sin ranking
          ni conclusión causal.
        </p>
        {data.comparisons.length ? (
          data.comparisons.map((comparison, index) => (
            <section className="team-cohort-section" key={index}>
              <h3>
                {comparison.scenario_title} · v{comparison.version_number}
              </h3>
              <CohortLabel series={comparison} />
              <ul className="team-comparison-list">
                {comparison.scores.map((item) => (
                  <li key={item.member.id}>
                    <Link to={`/app/team/${item.member.id}?${detailSearch}`}>
                      {item.member.display_name}
                    </Link>
                    <span>{item.evaluated_attempts} evaluadas</span>
                    <strong>{score(item.mean_overall)} / 100</strong>
                  </li>
                ))}
              </ul>
            </section>
          ))
        ) : (
          <p>
            Necesitas dos SDRs con evaluaciones de la misma versión y condiciones para comparar.
          </p>
        )}
      </section>
      <section className="dashboard-panel" aria-labelledby="team-scenarios-title">
        <h2 id="team-scenarios-title">Analítica por escenario</h2>
        <p className="dashboard-method">
          Versiones separadas. Intentos, participantes y puntuaciones de la muestra seleccionada.
        </p>
        {data.scenarios.length ? (
          data.scenarios.map((item) => (
            <section className="team-cohort-section" key={item.scenario_version_id}>
              <h3>
                {item.title} · v{item.version_number}
              </h3>
              <p>
                {item.sampled_attempts} intentos en muestra · {item.participants} SDRs
              </p>
              {item.series.length ? (
                item.series.map((series, index) => (
                  <div key={index}>
                    <CohortLabel series={series} />
                    <p>
                      <strong>{score(series.mean_overall)} / 100</strong> ·{' '}
                      {series.evaluated_attempts} evaluadas
                    </p>
                    <p className="dashboard-method">
                      {series.spin
                        .map(
                          (layer) =>
                            `${spinLabels[layer.layer]}: ${score(layer.score)} (${layer.evaluated_attempts})`,
                        )
                        .join(' · ')}
                    </p>
                  </div>
                ))
              ) : (
                <p>Puntuación N/A: sin evaluaciones completadas compatibles.</p>
              )}
            </section>
          ))
        ) : (
          <p>No hay intentos de escenarios en esta muestra.</p>
        )}
      </section>
    </>
  );
}
