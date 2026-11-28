import { useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link, Navigate, useNavigate } from 'react-router';
import { Brand } from '../../shared/ui/Brand';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { getOwnAssessments, startAssessment, statusLabels, type Assessment } from './api';
import '../dashboard/dashboard.css';
import './hiring.css';

export function CandidatePage() {
  const { client, session } = useAuth();
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ['candidate-assessments', session?.user.id, page],
    enabled: Boolean(session),
    queryFn: ({ signal }) => getOwnAssessments(client, page, signal),
    gcTime: 0,
    retry: false,
  });
  if (!session) return <Navigate to="/login" replace />;
  const data = query.error ? undefined : query.data;
  return (
    <main className="hiring-standalone">
      <title>Pein · Mis pruebas</title>
      <header className="hiring-bar">
        <Brand to="/candidate" />
        <Link to="/app/account">Cuenta</Link>
      </header>
      <h1>Mis pruebas</h1>
      <p>
        Dos o tres simulaciones, un intento por asignación y Coach desactivado. Los resultados
        siguen la política de tu invitación.
      </p>
      <button className="secondary-button" onClick={() => void query.refetch()}>
        Actualizar pruebas
      </button>
      {query.error ? (
        <ErrorState
          title="No hemos podido abrir tus pruebas"
          description={query.error.message}
          retry={() => void query.refetch()}
        />
      ) : query.isPending ? (
        <LoadingState label="Recuperando pruebas…" />
      ) : data?.length ? (
        data.map((assessment) => (
          <CandidateAssessment key={assessment.id} assessment={assessment} />
        ))
      ) : (
        <section className="dashboard-card">
          <h2>No hay pruebas en esta página</h2>
          <Link to="/invitation">Aceptar una invitación</Link>
        </section>
      )}
      <nav className="hiring-pagination" aria-label="Páginas de pruebas">
        <button disabled={page === 1} onClick={() => setPage(page - 1)}>
          Anterior
        </button>
        <span>Página {page}</span>
        <button disabled={data?.length !== 20} onClick={() => setPage(page + 1)}>
          Siguiente
        </button>
      </nav>
    </main>
  );
}

function CandidateAssessment({ assessment }: { assessment: Assessment }) {
  const { client } = useAuth();
  const navigate = useNavigate();
  const [hypothesis, setHypothesis] = useState('');
  const start = useMutation({
    mutationFn: (slot: string) => startAssessment(client, assessment, slot, hypothesis.trim()),
    onSuccess: ({ simulation_id }) =>
      void navigate(
        `/candidate-call/${assessment.organization_id}/${assessment.id}/${simulation_id}`,
      ),
  });
  const available = ['IN_PROGRESS', 'COMPLETED'].includes(assessment.status);
  function submit(event: FormEvent, slot: string) {
    event.preventDefault();
    start.mutate(slot);
  }
  return (
    <section className="dashboard-card hiring-assessment">
      <h2>{assessment.candidate_name}</h2>
      <p>
        {statusLabels[assessment.status]} · Caduca{' '}
        {new Date(assessment.expires_at).toLocaleString('es-ES')}
      </p>
      <p>
        {assessment.results_policy === 'WITHHELD'
          ? 'Los resultados se reservan al equipo de selección.'
          : 'Podrás abrir tus informes al completar todas las pruebas, mientras la invitación siga vigente.'}
      </p>
      {assessment.slots.map((slot) => (
        <article key={slot.id} className="hiring-slot">
          <h3>
            {slot.position}. {slot.scenario_title} · v{slot.version_number}
          </h3>
          <p>{statusLabels[slot.status] ?? slot.status}</p>
          <details>
            <summary>Brief público</summary>
            <p>
              {slot.public_brief.company_name} · {slot.public_brief.sector}
            </p>
            <p>
              {slot.public_brief.prospect_name} · {slot.public_brief.prospect_role}
            </p>
            <p>{slot.public_brief.description}</p>
            <p>Producto ofrecido: {slot.public_brief.offered_product}</p>
            <ul>
              {slot.public_brief.context.map((context, index) => (
                <li key={index}>{context}</li>
              ))}
            </ul>
          </details>
          {available && slot.status === 'NOT_STARTED' && slot.available ? (
            <form className="form-stack" onSubmit={(event) => submit(event, slot.id)}>
              <label>
                Hipótesis de pain
                <textarea
                  required
                  maxLength={2000}
                  value={hypothesis}
                  onChange={(event) => setHypothesis(event.target.value)}
                />
              </label>
              <button disabled={start.isPending || !hypothesis.trim()}>
                Iniciar prueba {slot.position}
              </button>
            </form>
          ) : available && slot.simulation_id && slot.status === 'RUNNING' ? (
            <Link
              className="button-link"
              to={`/candidate-call/${assessment.organization_id}/${assessment.id}/${slot.simulation_id}`}
            >
              Retomar prueba {slot.position}
            </Link>
          ) : null}
          {!slot.available && slot.status === 'NOT_STARTED' ? (
            <p>Escenario archivado. Contacta con quien te invitó.</p>
          ) : null}
          {assessment.status === 'COMPLETED' &&
          assessment.results_policy === 'AFTER_COMPLETION' &&
          slot.simulation_id ? (
            <Link
              to={`/candidate-report/${assessment.organization_id}/${assessment.id}/${slot.simulation_id}`}
            >
              Ver informe de la prueba {slot.position}
            </Link>
          ) : null}
        </article>
      ))}
      {start.error ? <p role="alert">{start.error.message}</p> : null}
    </section>
  );
}
