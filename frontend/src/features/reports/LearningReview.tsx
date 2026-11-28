import { spinLabels } from '../scenarios/types';
import {
  citationSelection,
  criterionLabels,
  painLabels,
  score,
  semanticLabels,
  type Report,
  type Result,
  type SelectTurn,
} from './types';

export function LearningReview({
  report,
  result,
  onSelect,
}: {
  report: Report;
  result: Result;
  onSelect: SelectTurn;
}) {
  const painFacts = result.facts.filter(
    (fact) =>
      fact.layer === 'PROBLEM' || fact.layer === 'IMPLICATION' || fact.layer === 'NEED_PAYOFF',
  );
  return (
    <>
      <section className="report-card" aria-labelledby="pain-heading">
        <h2 id="pain-heading">Hipótesis frente a realidad</h2>
        <div className="report-pain-grid">
          <div>
            <h3>Tu hipótesis inicial</h3>
            <p>{report.pain_hypothesis || 'No registraste una hipótesis.'}</p>
          </div>
          <div>
            <h3>Dolor expresado en la llamada</h3>
            <p>
              {result.metrics.pain_speaker
                ? painLabels[result.metrics.pain_speaker]
                : 'Sin dolor confirmado'}
            </p>
            {painFacts.length ? (
              <ul>
                {painFacts.map((fact) => (
                  <li key={fact.key}>
                    <button
                      className="report-text-button"
                      onClick={() => onSelect({ turnId: fact.prospect_turn_id })}
                    >
                      {fact.name}
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="report-note">
                No se revelaron hechos de problema, implicación o necesidad.
              </p>
            )}
          </div>
        </div>
        <p className="report-note">
          Compara tu hipótesis con los hechos y las palabras del prospecto. No se infiere
          automáticamente que la hipótesis sea correcta.
        </p>
      </section>
      <section id="report-learning" aria-labelledby="learning-heading">
        <h2 id="learning-heading">Evidencias y próximos pasos</h2>
        <div className="report-card">
          <h3>Hechos descubiertos</h3>
          {result.facts.length ? (
            <ul className="report-fact-list">
              {result.facts.map((fact) => (
                <li key={fact.key}>
                  <div>
                    <strong>{fact.name}</strong>
                    <span>
                      {spinLabels[fact.layer]} · Peso {fact.weight}
                    </span>
                  </div>
                  <p>{fact.description}</p>
                  <p className="report-note">
                    {fact.provenance === 'DISCOVERED_BY_QUESTION'
                      ? 'Descubierto por pregunta · Crédito completo'
                      : 'Ofrecido por el prospecto · Crédito del 25 %'}
                    {fact.pain_speaker ? ` · ${painLabels[fact.pain_speaker]}` : ''}
                  </p>
                  <div className="report-evidence-links">
                    {fact.question_turn_id ? (
                      <button
                        className="secondary-button"
                        onClick={() => onSelect({ turnId: fact.question_turn_id! })}
                      >
                        Ver pregunta
                      </button>
                    ) : null}
                    <button
                      className="secondary-button"
                      onClick={() => onSelect({ turnId: fact.prospect_turn_id })}
                    >
                      Ver respuesta
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p>No se revelaron hechos puntuables.</p>
          )}
        </div>
        <div className="report-card">
          <h3>Oportunidades no exploradas</h3>
          <p className="report-note">
            Hechos puntuables no revelados. La disponibilidad y las condiciones se refieren al
            recorrido realizado.
          </p>
          {result.missed_opportunities.length ? (
            <ul className="report-fact-list">
              {result.missed_opportunities.map((item) => (
                <li key={item.key}>
                  <div>
                    <strong>{item.name}</strong>
                    <span>
                      {spinLabels[item.layer]} · Peso {item.weight}
                    </span>
                  </div>
                  <p>{item.description}</p>
                  <p className="report-tag">
                    {item.available_during_call
                      ? 'Disponible durante la llamada'
                      : 'No llegó a estar disponible'}
                  </p>
                  <p>{item.importance}</p>
                  {item.missing_at_close.length ? (
                    <p className="report-note">
                      Condiciones pendientes al cierre: {item.missing_at_close.join('; ')}
                    </p>
                  ) : null}
                  <p>
                    <strong>Enfoque sugerido: </strong>
                    {item.suggested_approach}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p>No quedan oportunidades puntuables sin explorar.</p>
          )}
        </div>
        <div className="report-card">
          <h3>Evaluación de habilidades</h3>
          <p className="report-tag">
            {semanticLabels[result.semantic.status] ?? 'Estado semántico no disponible'}
          </p>
          <p className="report-note">
            Estos criterios necesitan evidencia y confianza mínima del 80 %. No alteran la
            puntuación global. Una cita válida no certifica la interpretación de la IA.
          </p>
          <div className="report-skill-grid">
            {Object.entries(criterionLabels).map(([criterion, label]) => {
              const feedback = result.semantic.feedback.find(
                (item) => item.criterion === criterion,
              );
              const dimension = result.dimensions.find((item) => item.name === criterion);
              return (
                <article key={criterion}>
                  <h4>
                    {label} <span>{score(dimension?.score)}</span>
                  </h4>
                  {feedback ? (
                    <>
                      <p>{feedback.explanation}</p>
                      <p className="report-note">
                        {feedback.confidence} % confianza ·{' '}
                        {feedback.accepted
                          ? 'Evidencia aceptada'
                          : 'Evidencia insuficiente, sin puntuación'}
                      </p>
                      {feedback.citations.map((citation, index) => (
                        <button
                          key={index}
                          className="report-citation"
                          onClick={() => onSelect(citationSelection(citation))}
                        >
                          <q>{citation.quote}</q>
                          <span>
                            Turno {citation.turn_index} ·{' '}
                            {citation.speaker === 'SDR' ? 'Tú' : 'Prospecto'}
                          </span>
                        </button>
                      ))}
                    </>
                  ) : (
                    <p className="report-note">Sin evaluación con evidencias suficientes.</p>
                  )}
                </article>
              );
            })}
          </div>
        </div>
      </section>
    </>
  );
}

export function CoachReview({ report, onSelect }: { report: Report; onSelect: SelectTurn }) {
  return (
    <section id="report-coach" className="report-card" aria-labelledby="coach-review-heading">
      <h2 id="coach-review-heading">Acompañamiento del coach</h2>
      {report.coach.length ? (
        <ul className="report-fact-list">
          {report.coach.map((item) => (
            <li key={item.id}>
              <p>{item.explanation}</p>
              <blockquote>{item.quote}</blockquote>
              <p>
                <strong>Recomendación: </strong>
                {item.recommendation}
              </p>
              <p className="report-note">
                {item.resolution === 'MODE_OFF'
                  ? 'Coach desactivado'
                  : item.resolution === 'REWIND'
                    ? 'Reintento aplicado'
                    : 'Continuación del intento'}
              </p>
              <button
                className="secondary-button"
                onClick={() => onSelect({ turnId: item.turn_id })}
              >
                Ver turno del coach
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p>Sin intervenciones en la rama evaluada.</p>
      )}
      {report.discarded_turn_count || report.discarded_coach_count ? (
        <p className="report-note">
          Los reintentos conservan {report.discarded_turn_count} turnos y{' '}
          {report.discarded_coach_count} intervenciones descartados. No forman parte de este
          transcript ni de sus puntuaciones.
        </p>
      ) : null}
    </section>
  );
}
