import { Lightbulb, RotateCcw } from 'lucide-react';
import type { SimulationSession } from './types';

export function CoachPanel({
  intervention,
  busy,
  error,
  onContinue,
  onRetry,
  onDisable,
}: {
  intervention: NonNullable<SimulationSession['coach_intervention']>;
  busy: boolean;
  error: string | undefined;
  onContinue: () => void;
  onRetry: () => void;
  onDisable: () => void;
}) {
  return (
    <section className="coach-panel" aria-labelledby="coach-heading" aria-live="polite">
      <div className="coach-heading">
        <Lightbulb size={22} aria-hidden="true" />
        <div>
          <span>Coach · Llamada en pausa</span>
          <h2 id="coach-heading">Un momento para pensar</h2>
        </div>
      </div>
      <blockquote>{intervention.quote}</blockquote>
      <p>{intervention.explanation}</p>
      <p className="coach-recommendation">{intervention.recommendation}</p>
      <p className="field-assistance">
        Al reintentar recuperarás el estado anterior a este turno. El intento original queda
        guardado.
      </p>
      <div className="coach-actions">
        <button type="button" onClick={onRetry} disabled={busy}>
          <RotateCcw size={17} aria-hidden="true" /> Reintentar desde el último turno
        </button>
        <button type="button" onClick={onContinue} disabled={busy}>
          Continuar con este intento
        </button>
        <button type="button" onClick={onDisable} disabled={busy}>
          Desactivar coach y continuar
        </button>
      </div>
      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}
