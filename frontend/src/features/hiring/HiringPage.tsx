import { useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { apiRequest } from '../../shared/api/client';
import type { components } from '../../shared/api/schema';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import {
  compareCandidates,
  createInvitation,
  getCandidates,
  hiringKey,
  hiringPath,
  statusLabels,
  type Assessment,
  type InviteInput,
} from './api';
import '../dashboard/dashboard.css';
import './hiring.css';

export function HiringPage() {
  const { session } = useAuth();
  const { selectedOrganizationId: organization } = useWorkspace();
  return <HiringContent key={`${session?.user.id}/${organization}`} organization={organization} />;
}

function HiringContent({ organization }: { organization: string }) {
  const { client, session } = useAuth();
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string[]>([]);
  const [compared, setCompared] = useState<string[]>([]);
  const roster = useQuery({
    queryKey: hiringKey(session?.user.id ?? '', organization, page),
    enabled: Boolean(organization),
    queryFn: ({ signal }) => getCandidates(client, organization, page, signal),
    gcTime: 0,
    retry: false,
  });
  const catalog = useQuery({
    queryKey: ['hiring-versions', session?.user.id, organization],
    enabled: Boolean(organization && !roster.error && roster.data),
    queryFn: ({ signal }) =>
      apiRequest<components['schemas']['TrainingCatalogResponse']>(
        client,
        `/organizations/${organization}/training`,
        { signal },
      ),
    gcTime: 0,
    retry: false,
  });
  const comparison = useQuery({
    queryKey: ['hiring-comparison', session?.user.id, organization, compared],
    enabled: compared.length >= 2 && !roster.error,
    queryFn: ({ signal }) => compareCandidates(client, organization, compared, signal),
    gcTime: 0,
    retry: false,
  });
  const data = roster.error ? undefined : roster.data;
  return (
    <div className="dashboard-page hiring-manager">
      <title>Pein · Selección</title>
      <header className="dashboard-heading">
        <p className="eyebrow">Selección</p>
        <h1>Candidatos en práctica</h1>
        <p>
          Invita a una batería de dos o tres versiones publicadas. Cada prueba admite un intento sin
          coach.
        </p>
      </header>
      {!organization ? (
        <p>Selecciona una organización desde Cuenta.</p>
      ) : roster.error ? (
        <ErrorState
          title="Selección no está disponible"
          description={roster.error.message}
          retry={() => void roster.refetch()}
        />
      ) : roster.isPending ? (
        <LoadingState label="Recuperando candidatos…" />
      ) : (
        <>
          <InvitationForm
            organization={organization}
            versions={catalog.error ? [] : (catalog.data?.scenarios ?? [])}
            onCreated={() => void roster.refetch()}
          />
          {catalog.error ? <p role="alert">{catalog.error.message}</p> : null}
          <section className="dashboard-card">
            <h2>Baterías de candidatos</h2>
            <button className="secondary-button" onClick={() => void roster.refetch()}>
              Actualizar candidatos
            </button>
            {data?.length ? (
              data.map((assessment) => (
                <section key={assessment.id}>
                  <label className="hiring-version">
                    <input
                      type="checkbox"
                      checked={selected.includes(assessment.id)}
                      disabled={!selected.includes(assessment.id) && selected.length >= 20}
                      onChange={(event) =>
                        setSelected(
                          event.target.checked
                            ? [...selected, assessment.id]
                            : selected.filter((id) => id !== assessment.id),
                        )
                      }
                    />
                    Comparar {assessment.candidate_name}
                  </label>
                  <CandidateCard assessment={assessment} onChanged={() => void roster.refetch()} />
                </section>
              ))
            ) : (
              <p>No hay candidatos en esta página.</p>
            )}
            <nav className="hiring-pagination" aria-label="Páginas de candidatos">
              <button disabled={page === 1} onClick={() => setPage(page - 1)}>
                Anterior
              </button>
              <span>Página {page}</span>
              <button disabled={data?.length !== 20} onClick={() => setPage(page + 1)}>
                Siguiente
              </button>
            </nav>
          </section>
          <section className="dashboard-card hiring-comparison">
            <h2>Comparación de candidatos</h2>
            <p>
              Selecciona al menos dos baterías. Se comparan sólo resultados válidos de la misma
              versión, rúbrica y condiciones, por nombre y sin ranking.
            </p>
            <button
              disabled={selected.length < 2 || comparison.isFetching}
              onClick={() => setCompared([...selected])}
            >
              Comparar selección
            </button>
            {comparison.error ? (
              <p role="alert">{comparison.error.message}</p>
            ) : compared.length >= 2 && !comparison.isFetching && comparison.data?.length === 0 ? (
              <p>
                No hay dos candidatos con evaluaciones compatibles. Solicita las evaluaciones y
                comprueba las versiones.
              </p>
            ) : null}
            {(comparison.error ? undefined : comparison.data)?.map((group, index) => (
              <article key={`${group.scenario_version_id}/${index}`}>
                <h3>
                  {group.scenario_title} · v{group.version_number}
                </h3>
                <p>
                  Rúbrica {group.rubric_version} · {group.semantic_status} · Sin asistencia
                </p>
                <table>
                  <thead>
                    <tr>
                      <th>Candidato</th>
                      <th>Media / 100</th>
                      <th>Pruebas evaluadas</th>
                    </tr>
                  </thead>
                  <tbody>
                    {group.scores.map((score) => (
                      <tr key={score.member.id}>
                        <td>{score.member.display_name}</td>
                        <td>{score.mean_overall}</td>
                        <td>{score.evaluated_attempts}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </article>
            ))}
          </section>
        </>
      )}
    </div>
  );
}

function InvitationForm({
  organization,
  versions,
  onCreated,
}: {
  organization: string;
  versions: components['schemas']['PracticeSummaryResponse'][];
  onCreated: () => void;
}) {
  const { client } = useAuth();
  const [chosen, setChosen] = useState<string[]>([]);
  const [link, setLink] = useState('');
  const invitation = useMutation({
    mutationFn: (body: InviteInput) => createInvitation(client, organization, body),
    onSuccess: (result) => {
      setLink(`${window.location.origin}/invitation#token=${result.token}`);
      onCreated();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setLink('');
    invitation.mutate({
      candidate_name: String(values.get('name')).trim(),
      email: String(values.get('email')).trim(),
      scenario_version_ids: chosen,
      expires_at: new Date(String(values.get('expires'))).toISOString(),
      results_policy: values.get('policy') === 'AFTER_COMPLETION' ? 'AFTER_COMPLETION' : 'WITHHELD',
    });
  }
  return (
    <section className="dashboard-card">
      <h2>Invitar candidato</h2>
      <form className="form-stack" onSubmit={submit}>
        <label>
          Nombre del candidato
          <input name="name" required maxLength={100} />
        </label>
        <label>
          Correo del candidato
          <input type="email" name="email" required maxLength={254} />
        </label>
        <label>
          Caducidad (hora local)
          <input type="datetime-local" name="expires" required />
        </label>
        <label>
          Resultados para el candidato
          <select name="policy">
            <option value="WITHHELD">Reservados al manager</option>
            <option value="AFTER_COMPLETION">Disponibles al terminar todas las pruebas</option>
          </select>
        </label>
        <fieldset>
          <legend>Versiones publicadas: selecciona dos o tres</legend>
          {versions.map((version) => (
            <label key={version.scenario_version_id} className="hiring-version">
              <input
                type="checkbox"
                checked={chosen.includes(version.scenario_version_id)}
                disabled={!chosen.includes(version.scenario_version_id) && chosen.length >= 3}
                onChange={(event) =>
                  setChosen(
                    event.target.checked
                      ? [...chosen, version.scenario_version_id]
                      : chosen.filter((id) => id !== version.scenario_version_id),
                  )
                }
              />
              {version.title} · v{version.version_number}
            </label>
          ))}
          {!versions.length ? (
            <p>Publica al menos dos escenarios activos para preparar una batería.</p>
          ) : null}
        </fieldset>
        <button disabled={invitation.isPending || chosen.length < 2}>
          {invitation.isPending ? 'Creando…' : 'Crear invitación'}
        </button>
      </form>
      {invitation.error ? <p role="alert">{invitation.error.message}</p> : null}
      {link ? (
        <div role="status">
          <p>
            Invitación creada. Copia y entrega este enlace al candidato. Sólo se muestra ahora; no
            se envía correo automáticamente.
          </p>
          <label>
            Enlace de invitación
            <textarea
              className="hiring-link"
              readOnly
              value={link}
              onFocus={(event) => event.target.select()}
            />
          </label>
          <button className="secondary-button" onClick={() => setLink('')}>
            Ocultar enlace
          </button>
        </div>
      ) : null}
    </section>
  );
}

function CandidateCard({
  assessment,
  onChanged,
}: {
  assessment: Assessment;
  onChanged: () => void;
}) {
  const { client } = useAuth();
  const [confirm, setConfirm] = useState(false);
  const base = `${hiringPath(assessment.organization_id)}/${assessment.id}`;
  const revoke = useMutation({
    mutationFn: () => apiRequest(client, `${base}/revoke`, { method: 'PATCH' }),
    onSuccess: () => {
      setConfirm(false);
      onChanged();
    },
  });
  const evaluate = useMutation({
    mutationFn: () =>
      apiRequest<components['schemas']['EvaluationsRequested']>(client, `${base}/evaluate`, {
        method: 'POST',
      }),
  });
  return (
    <article className="hiring-slot">
      <h3>{assessment.candidate_name}</h3>
      <p>
        {assessment.email} · {statusLabels[assessment.status]}
      </p>
      <p>
        Caduca {new Date(assessment.expires_at).toLocaleString('es-ES')} ·{' '}
        {assessment.results_policy === 'WITHHELD'
          ? 'Resultados reservados'
          : 'Resultados al completar batería'}
      </p>
      {assessment.slots.map((slot) => (
        <p key={slot.id}>
          {slot.position}. {slot.scenario_title} · v{slot.version_number} ·{' '}
          {statusLabels[slot.status] ?? slot.status}
          {slot.status === 'ENDED' && slot.simulation_id ? (
            <>
              {' '}
              ·{' '}
              <Link
                to={`/hiring-report/${assessment.organization_id}/${assessment.id}/${slot.simulation_id}`}
              >
                Ver informe de {assessment.candidate_name}, prueba {slot.position}
              </Link>
            </>
          ) : null}
        </p>
      ))}
      <div className="hiring-actions">
        <button
          disabled={evaluate.isPending || !assessment.slots.some((slot) => slot.status === 'ENDED')}
          onClick={() => evaluate.mutate()}
        >
          Evaluar pruebas finalizadas
        </button>
        {assessment.status !== 'REVOKED' ? (
          <button className="secondary-button" onClick={() => setConfirm(true)}>
            Revocar invitación
          </button>
        ) : null}
        {confirm ? (
          <>
            <span>¿Revocar el acceso del candidato?</span>
            <button className="secondary-button" onClick={() => setConfirm(false)}>
              Conservar invitación
            </button>
            <button disabled={revoke.isPending} onClick={() => revoke.mutate()}>
              Confirmar revocación
            </button>
          </>
        ) : null}
      </div>
      {evaluate.data ? (
        <p role="status">
          Evaluaciones solicitadas: {evaluate.data.requested}. Abre el informe para seguir su
          estado.
        </p>
      ) : null}
      {evaluate.error || revoke.error ? (
        <p role="alert">{evaluate.error?.message ?? revoke.error?.message}</p>
      ) : null}
    </article>
  );
}
