import { useState } from 'react';
import { highlightParts, time, type Report, type Selection, type SelectTurn } from './types';

export function ConversationReview({
  report,
  selection,
  onSelect,
  search,
  setSearch,
  speaker,
  setSpeaker,
  participantLabel = 'Tú',
  onMark,
}: {
  report: Report;
  selection: Selection | null;
  onSelect: SelectTurn;
  search: string;
  setSearch: (value: string) => void;
  speaker: string;
  setSpeaker: (value: string) => void;
  participantLabel?: string;
  onMark?: (turn: Report['turns'][number]) => void;
}) {
  const [eventFilter, setEventFilter] = useState('all');
  const events = report.timeline.filter(
    (event) =>
      eventFilter === 'all' ||
      (eventFilter === 'facts'
        ? event.event_type.startsWith('Fact')
        : eventFilter === 'coach'
          ? event.event_type.startsWith('Coach') || event.event_type === 'RewindApplied'
          : eventFilter === 'state'
            ? event.event_type === 'StateChanged'
            : event.event_type.startsWith('Meeting') ||
              event.event_type === 'PointOfNoReturnReached'),
  );
  const turns = report.turns.filter(
    (turn) =>
      (speaker === 'all' || turn.speaker === speaker) &&
      turn.text.toLocaleLowerCase('es').includes(search.toLocaleLowerCase('es')),
  );
  return (
    <section id="report-conversation" aria-labelledby="conversation-heading">
      <h2 id="conversation-heading">Revisa la conversación</h2>
      <div className="report-review-grid">
        <aside className="report-card report-timeline" aria-label="Timeline de la llamada">
          <h3>Timeline</h3>
          <label htmlFor="event-filter">Eventos</label>
          <select
            id="event-filter"
            value={eventFilter}
            onChange={(event) => setEventFilter(event.target.value)}
          >
            <option value="all">Todos</option>
            <option value="facts">Hechos</option>
            <option value="state">Estado</option>
            <option value="coach">Coach y reintentos</option>
            <option value="meeting">Reunión y pérdida</option>
          </select>
          <ol>
            {events.map((event) => (
              <li key={event.id}>
                <time>{time(event.active_seconds)}</time>
                {event.turn_id ? (
                  <button
                    className="report-text-button"
                    onClick={() => onSelect({ turnId: event.turn_id! })}
                  >
                    {event.label}
                  </button>
                ) : (
                  <span>{event.label}</span>
                )}
              </li>
            ))}
          </ol>
          {!events.length ? <p>Sin eventos de este tipo.</p> : null}
        </aside>
        <div className="report-card report-transcript">
          <h3>Transcript anotado</h3>
          <div className="report-transcript-filters">
            <label>
              Buscar en el transcript
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>
            <label>
              Hablante
              <select value={speaker} onChange={(event) => setSpeaker(event.target.value)}>
                <option value="all">Ambos</option>
                <option value="SDR">{participantLabel}</option>
                <option value="PROSPECT">Prospecto</option>
              </select>
            </label>
          </div>
          <p className="report-note">
            Pulsa un evento o una cita para ir a su turno. Las citas resaltadas usan el texto
            confirmado.
          </p>
          {turns.map((turn) => {
            const active = selection?.turnId === turn.id;
            const parts = highlightParts(turn.text, active ? selection : null);
            return (
              <article
                key={turn.id}
                id={`report-turn-${turn.id}`}
                tabIndex={-1}
                className={`report-turn ${active ? 'is-selected' : ''}`}
              >
                <header>
                  <strong>
                    {turn.speaker === 'SDR' ? participantLabel : report.prospect_name}
                  </strong>
                  <span>
                    Turno {turn.turn_index} · {time(turn.active_seconds)}
                  </span>
                </header>
                <p>
                  {parts.before}
                  {parts.match ? <mark>{parts.match}</mark> : null}
                  {parts.after || null}
                </p>
                {onMark && turn.speaker === 'SDR' ? (
                  <button type="button" className="report-text-button" onClick={() => onMark(turn)}>
                    Marcar buen momento · Turno {turn.turn_index}
                  </button>
                ) : null}
                {turn.annotations.length ? (
                  <ul className="report-annotations">
                    {turn.annotations.map((annotation, index) => (
                      <li key={index} className={annotation.accepted ? '' : 'is-unscored'}>
                        {annotation.quote && annotation.start != null && annotation.end != null ? (
                          <button
                            className="report-text-button"
                            onClick={() =>
                              onSelect({
                                turnId: turn.id,
                                start: annotation.start!,
                                end: annotation.end!,
                                quote: annotation.quote!,
                              })
                            }
                          >
                            {annotation.label}
                          </button>
                        ) : (
                          <span>{annotation.label}</span>
                        )}
                        {annotation.source === 'observation' ? null : (
                          <small>
                            {' '}
                            ·{' '}
                            {annotation.source === 'semantic'
                              ? 'IA'
                              : annotation.source === 'sealed'
                                ? 'Prospecto'
                                : 'Regla'}
                            {annotation.confidence != null
                              ? ` · ${annotation.confidence} % confianza`
                              : ''}
                            {annotation.accepted ? '' : ' · No aceptada'}
                          </small>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </article>
            );
          })}
          {!turns.length ? (
            <p>
              {report.turns.length
                ? 'No hay turnos que coincidan con tus filtros.'
                : 'La llamada terminó sin conversación.'}
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}
