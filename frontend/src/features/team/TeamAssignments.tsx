import { useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useAuth } from '../auth/context';
import { date } from '../dashboard/types';
import { cancelAssignment, createAssignment } from './api';
import type { Team } from './types';

export function TeamAssignments({
  data,
  organization,
  asOf,
  saved,
  paginate,
}: {
  data: Team;
  organization: string;
  asOf: number;
  saved: () => Promise<unknown>;
  paginate: (page: number) => void;
}) {
  const { client } = useAuth();
  const [confirm, setConfirm] = useState('');
  const [notice, setNotice] = useState('');
  const create = useMutation({
    mutationFn: (values: { participant: string; version: string; due: string | null }) =>
      createAssignment(client, organization, values.participant, values.version, values.due),
    onSuccess: async () => {
      setNotice('Asignación guardada.');
      await saved();
    },
  });
  const cancel = useMutation({
    mutationFn: (id: string) => cancelAssignment(client, organization, id),
    onSuccess: async () => {
      setConfirm('');
      setNotice('Asignación cancelada.');
      await saved();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice('');
    const values = new FormData(event.currentTarget);
    const due = String(values.get('due') ?? '');
    create.mutate({
      participant: String(values.get('participant')),
      version: String(values.get('version')),
      due: due ? new Date(`${due}T23:59:59Z`).toISOString() : null,
    });
  }
  return (
    <section className="dashboard-panel" aria-labelledby="team-assignments-title">
      <h2 id="team-assignments-title">Asignaciones de práctica</h2>
      <p className="dashboard-method">
        Elige un SDR de esta página y una versión publicada. El plazo usa UTC. Finalizar la llamada
        completa la asignación; no acredita una competencia.
      </p>
      {data.members.length && data.versions.length ? (
        <form className="team-assignment-form" onSubmit={submit}>
          <label>
            SDR
            <select name="participant" aria-label="SDR para asignar" required>
              {data.members.map((item) => (
                <option key={item.member.id} value={item.member.id}>
                  {item.member.display_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Versión publicada
            <select name="version" aria-label="Versión para asignar" required>
              {data.versions.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title} · v{item.number}
                </option>
              ))}
            </select>
          </label>
          <label>
            Plazo opcional (UTC)
            <input type="date" name="due" />
          </label>
          <button disabled={create.isPending}>Asignar práctica</button>
        </form>
      ) : (
        <p>Necesitas SDRs activos y al menos una versión publicada para asignar prácticas.</p>
      )}
      {data.versions_truncated ? (
        <p role="status">El selector muestra las primeras 200 versiones publicadas por título.</p>
      ) : null}
      {create.error ? <p role="alert">{create.error.message}</p> : null}
      {cancel.error ? <p role="alert">{cancel.error.message}</p> : null}
      {notice ? <p role="status">{notice}</p> : null}
      <ul className="team-assignment-list">
        {data.assignments.map((view) => {
          const item = view.assignment;
          const state = view.cancelled_at
            ? 'Cancelada'
            : item.completed_attempts
              ? 'Completada'
              : !item.available
                ? 'Escenario archivado'
                : item.due_at && new Date(item.due_at).getTime() < asOf
                  ? 'Plazo vencido'
                  : 'Pendiente';
          return (
            <li key={item.id}>
              <div>
                <strong>{view.member.display_name}</strong>
                <p>
                  {item.scenario_title} · v{item.version_number}
                </p>
                <p>
                  {state} · {item.completed_attempts} llamadas completadas
                  {item.due_at ? ` · Plazo: ${date(item.due_at)}` : ''}
                </p>
              </div>
              {!view.cancelled_at ? (
                confirm === item.id ? (
                  <div className="team-cancel-actions">
                    <span>¿Cancelar esta asignación?</span>
                    <button
                      className="secondary-button"
                      disabled={cancel.isPending}
                      onClick={() => cancel.mutate(item.id)}
                    >
                      Confirmar cancelación
                    </button>
                    <button className="text-button" onClick={() => setConfirm('')}>
                      Conservar
                    </button>
                  </div>
                ) : (
                  <button className="secondary-button" onClick={() => setConfirm(item.id)}>
                    Cancelar asignación
                  </button>
                )
              ) : null}
            </li>
          );
        })}
      </ul>
      {!data.assignments.length ? <p>No hay asignaciones para los SDRs seleccionados.</p> : null}
      <nav className="dashboard-pagination" aria-label="Páginas de asignaciones">
        <button
          className="secondary-button"
          disabled={data.assignment_page <= 1}
          onClick={() => paginate(data.assignment_page - 1)}
        >
          Anterior
        </button>
        <span>
          Asignaciones · Página {data.assignment_page} de{' '}
          {Math.max(1, Math.ceil(data.total_assignments / data.page_size))}
        </span>
        <button
          className="secondary-button"
          disabled={data.assignment_page * data.page_size >= data.total_assignments}
          onClick={() => paginate(data.assignment_page + 1)}
        >
          Siguiente
        </button>
      </nav>
    </section>
  );
}
