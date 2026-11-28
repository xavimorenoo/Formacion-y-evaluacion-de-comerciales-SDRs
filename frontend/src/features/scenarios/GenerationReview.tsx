import type { components } from '../../shared/api/schema';
import './generation.css';

const outcomeLabels = {
  MEETING_BOOKED: 'Reunión aceptada',
  QUALIFIED_MEETING_BOOKED: 'Reunión cualificada',
  LOST: 'Llamada perdida',
  INCOMPLETE: 'Llamada incompleta',
};

export function GenerationReview({
  generation,
  checked,
  disabled,
  onChange,
}: {
  generation: components['schemas']['GenerationMetadataSchema'];
  checked: boolean;
  disabled: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <section className="generation-review" aria-label="Revisión de la propuesta generada">
      <p className="eyebrow">
        {generation.provider === 'fake' ? 'Modo de prueba · Ejemplo ficticio' : 'Propuesta de IA'}
      </p>
      <h2>Revisa antes de publicar</h2>
      <p>
        Estas son las notas y los desenlaces previstos de la propuesta inicial. Las reglas de la
        llamada determinan el resultado real.
      </p>
      <div className="generation-review-grid">
        <div>
          <h3>Supuestos para revisar</h3>
          <ul>
            {generation.review_notes.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
        </div>
        <div>
          <h3>Desenlaces previstos</h3>
          <ul>
            {generation.outcomes.map((item) => (
              <li key={item.outcome}>
                <strong>{outcomeLabels[item.outcome]}</strong>
                <p>{item.explanation}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <label className="generation-confirm">
        <input
          type="checkbox"
          checked={checked}
          disabled={disabled}
          onChange={(event) => onChange(event.target.checked)}
        />{' '}
        He revisado la coherencia del caso y el contenido antes de publicarlo.
      </label>
      <small>
        Guarda primero los cambios. Cada edición o nueva revisión del borrador requiere confirmar de
        nuevo.
      </small>
    </section>
  );
}
