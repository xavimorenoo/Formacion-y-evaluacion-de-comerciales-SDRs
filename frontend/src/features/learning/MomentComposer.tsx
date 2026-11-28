import { useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useAuth } from '../auth/context';
import { spinLabels } from '../scenarios/types';
import type { components } from '../../shared/api/schema';
import type { Report } from '../reports/types';
import { createMoment, type Detail } from './api';

export function MomentComposer({
  detail,
  turn,
  onClose,
  onSaved,
}: {
  detail: Detail;
  turn: Report['turns'][number];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { client } = useAuth();
  const [id] = useState(() => crypto.randomUUID());
  const [title, setTitle] = useState('');
  const [explanation, setExplanation] = useState('');
  const [spin, setSpin] = useState<components['schemas']['SpinLayer'] | ''>('');
  const [objection, setObjection] = useState('');
  const mutation = useMutation({
    mutationFn: () =>
      createMoment(client, detail.replay.organization_id, {
        id,
        replay_id: detail.replay.id,
        turn_id: turn.id,
        title: title.trim(),
        explanation: explanation.trim(),
        spin: spin || null,
        objection: objection || null,
      }),
    onSuccess: onSaved,
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    mutation.mutate();
  }
  return (
    <section className="report-card moment-composer" aria-label="Crear momento">
      <h2>{detail.can_publish ? 'Publicar un buen momento' : 'Proponer un buen momento'}</h2>
      <blockquote>{turn.text}</blockquote>
      <p>
        Explica el aprendizaje de este turno.{' '}
        {detail.can_publish
          ? 'Tu selección se publicará en la biblioteca.'
          : 'Un manager revisará la propuesta antes de publicarla.'}
      </p>
      <form onSubmit={submit}>
        <label>
          Título del momento
          <input
            required
            maxLength={160}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </label>
        <label>
          Por qué es un buen momento
          <textarea
            required
            maxLength={1000}
            value={explanation}
            onChange={(event) => setExplanation(event.target.value)}
          />
        </label>
        <div className="learning-filters">
          <label>
            Capa SPIN
            <select
              value={spin}
              onChange={(event) =>
                setSpin(event.target.value as components['schemas']['SpinLayer'] | '')
              }
            >
              <option value="">Sin clasificar</option>
              {Object.entries(spinLabels).map(([value, label]) => (
                <option value={value} key={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Objeción de la llamada
            <select value={objection} onChange={(event) => setObjection(event.target.value)}>
              <option value="">Sin objeción</option>
              {detail.objections.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
        </div>
        <p className="report-note">
          {detail.replay.industry} · {detail.replay.persona} · {detail.replay.product}
        </p>
        <div className="learning-actions">
          <button
            type="submit"
            disabled={mutation.isPending || !title.trim() || !explanation.trim()}
          >
            {mutation.isPending
              ? 'Guardando…'
              : detail.can_publish
                ? 'Guardar y publicar momento'
                : 'Enviar propuesta'}
          </button>
          <button type="button" onClick={onClose} disabled={mutation.isPending}>
            Cancelar
          </button>
        </div>
        {mutation.error ? <p role="alert">{mutation.error.message}</p> : null}
      </form>
    </section>
  );
}
