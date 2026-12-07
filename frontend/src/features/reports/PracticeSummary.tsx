import type { ReactNode } from 'react';
import { Link } from 'react-router';
import {
  citationSelection,
  highlightParts,
  type Report,
  type Result,
  type Selection,
  type SelectTurn,
} from './types';

type Evidence = {
  selection: Selection;
  turnIndex: number;
  speaker: Report['turns'][number]['speaker'];
  quote: string;
};

function practiceEvidence(report: Report, result: Result): Evidence[] {
  const rows: Evidence[] = [];
  for (const feedback of result.semantic.feedback) {
    if (!feedback.accepted) continue;
    for (const citation of feedback.citations) {
      const turn = report.turns.find(({ id }) => id === citation.turn_id);
      const selection = citationSelection(citation);
      if (
        !turn ||
        turn.speaker !== citation.speaker ||
        !highlightParts(turn.text, selection).match ||
        rows.some(({ selection: existing }) => existing.turnId === turn.id)
      )
        continue;
      rows.push({
        selection,
        turnIndex: turn.turn_index,
        speaker: turn.speaker,
        quote: citation.quote,
      });
      if (rows.length === 2) return rows;
    }
  }
  if (rows.length) return rows;

  const strongestFact = [...result.facts].sort((a, b) => b.weight - a.weight)[0];
  return [strongestFact?.question_turn_id, strongestFact?.prospect_turn_id].flatMap((turnId) => {
    const turn = report.turns.find(({ id }) => id === turnId);
    return turn
      ? [
          {
            selection: { turnId: turn.id },
            turnIndex: turn.turn_index,
            speaker: turn.speaker,
            quote: turn.text,
          },
        ]
      : [];
  });
}

export type PracticeSummaryContext = {
  report: Report;
  onSelect: SelectTurn;
  repeatUrl: string | undefined;
};

export function PracticeSummary({
  result,
  report,
  onSelect,
  repeatUrl,
  overall,
  spin,
}: PracticeSummaryContext & { result: Result; overall: ReactNode; spin: ReactNode }) {
  const next = result.missed_opportunities
    .filter((item) => item.available_during_call)
    .sort((a, b) => b.weight - a.weight)[0];
  const evidence = practiceEvidence(report, result);

  return (
    <>
      <div className="practice-result-grid">
        {overall}
        <article className="report-card practice-next-exercise">
          <h2>En tu próxima llamada</h2>
          <p>
            {next?.suggested_approach ||
              'Revisa la conversación y elige una pregunta que quieras practicar de nuevo.'}
          </p>
          {repeatUrl ? (
            <Link className="button-link practice-repeat-button" to={repeatUrl}>
              Repetir práctica
            </Link>
          ) : null}
        </article>
      </div>
      <div className="practice-evidence-grid">
        <div className="practice-report-evidence">
          <h2>Evidencias</h2>
          {evidence.length ? (
            <ul>
              {evidence.map(({ selection, turnIndex, speaker, quote }) => (
                <li key={selection.turnId}>
                  <p>
                    <strong>{speaker === 'SDR' ? 'Tú' : report.prospect_name}</strong>{' '}
                    <q>{quote}</q>
                  </p>
                  <button
                    type="button"
                    className="report-text-button practice-evidence-link"
                    aria-label={`Ir al turno ${turnIndex}`}
                    onClick={() => onSelect(selection)}
                  >
                    Ir al turno
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="report-note">Sin evidencias puntuables en esta llamada.</p>
          )}
          <a href="#report-conversation">Ver conversación</a>
        </div>
        {spin}
      </div>
    </>
  );
}
