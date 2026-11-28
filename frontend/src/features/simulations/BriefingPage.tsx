import { useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ArrowLeft, Clock3, ExternalLink, Gauge, Play, ShieldCheck } from 'lucide-react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { getBriefing, startSimulation, trainingKeys } from './api';
import { difficultyLabels, durationLabel } from './types';

export function BriefingPage() {
  const { scenarioId = '' } = useParams();
  const [search] = useSearchParams();
  const versionId = search.get('version') ?? '';
  const { client, session } = useAuth();
  const { selectedOrganizationId } = useWorkspace();
  const navigate = useNavigate();
  const [hypothesis, setHypothesis] = useState('');
  const [coachEnabled, setCoachEnabled] = useState(false);
  const query = useQuery({
    queryKey: trainingKeys.briefing(
      session?.user.id ?? '',
      selectedOrganizationId,
      scenarioId,
      versionId,
    ),
    enabled: Boolean(selectedOrganizationId && scenarioId),
    queryFn: ({ signal }) =>
      getBriefing(client, selectedOrganizationId, scenarioId, signal, versionId),
  });
  const start = useMutation({
    mutationFn: () =>
      startSimulation(
        client,
        selectedOrganizationId,
        query.data?.scenario_version_id ?? '',
        hypothesis.trim(),
        coachEnabled ? 'ON' : 'OFF',
      ),
    onSuccess: async (simulation) => {
      await navigate(`/simulation/${selectedOrganizationId}/${simulation.id}`);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (hypothesis.trim()) start.mutate();
  }
  if (query.isPending) return <LoadingState label="Cargando el briefing…" />;
  if (query.error || !query.data) {
    return (
      <ErrorState
        title="No hemos podido abrir el briefing"
        description={query.error?.message ?? 'El escenario no está disponible.'}
        retry={() => void query.refetch()}
      />
    );
  }
  const briefing = query.data;
  const publicBrief = briefing.public_brief;
  const publicInformation = publicBrief.public_information ?? [];
  const context = publicBrief.context ?? [];
  return (
    <>
      <title>{`Pein · Briefing · ${briefing.title}`}</title>
      <Link className="briefing-back" to="/app/training">
        <ArrowLeft size={17} aria-hidden="true" /> Volver a entrenamiento
      </Link>
      <header className="briefing-heading">
        <h1>{briefing.title}</h1>
        <p>{briefing.description}</p>
        <p>Versión {briefing.version_number}</p>
        <Link to={`/app/benchmarks/${briefing.scenario_version_id}`}>
          Ver mis intentos de esta versión
        </Link>
        <span>
          <ShieldCheck size={16} aria-hidden="true" /> Solo se muestra información disponible para
          el comercial.
        </span>
      </header>
      <div className="briefing-layout">
        <div className="briefing-information">
          <section>
            <h2>Tu objetivo</h2>
            <p>{briefing.description}</p>
          </section>
          <section>
            <h2>Empresa</h2>
            <dl className="company-details">
              <div>
                <dt>Nombre</dt>
                <dd>{publicBrief.company_name}</dd>
              </div>
              <div>
                <dt>Sector</dt>
                <dd>{publicBrief.sector}</dd>
              </div>
              <div>
                <dt>Interlocutor</dt>
                <dd>
                  {publicBrief.prospect_name} · {publicBrief.prospect_role}
                </dd>
              </div>
              {publicBrief.employee_count ? (
                <div>
                  <dt>Tamaño</dt>
                  <dd>{publicBrief.employee_count} empleados</dd>
                </div>
              ) : null}
              {publicBrief.country ? (
                <div>
                  <dt>País</dt>
                  <dd>{publicBrief.country}</dd>
                </div>
              ) : null}
              {publicBrief.website ? (
                <div>
                  <dt>Sitio web</dt>
                  <dd>
                    <a href={publicBrief.website} target="_blank" rel="noreferrer">
                      {new URL(publicBrief.website).hostname}
                      <ExternalLink size={14} aria-hidden="true" />
                    </a>
                  </dd>
                </div>
              ) : null}
              <div>
                <dt>Producto a ofrecer</dt>
                <dd>{publicBrief.offered_product}</dd>
              </div>
            </dl>
          </section>
          <section>
            <h2>Información pública</h2>
            <p>{publicBrief.description}</p>
            {publicInformation.length ? (
              <ul className="public-information-list">
                {publicInformation.map((item) => (
                  <li key={item.key}>
                    <span>{item.statement}</span>
                    {item.source_url ? (
                      <a href={item.source_url} target="_blank" rel="noreferrer">
                        Fuente <ExternalLink size={13} aria-hidden="true" />
                      </a>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
          <section>
            <h2>Contexto de la llamada</h2>
            {context.length ? (
              context.map((paragraph) => <p key={paragraph}>{paragraph}</p>)
            ) : (
              <p>Es una primera conversación para comprender la situación de la empresa.</p>
            )}
          </section>
        </div>
        <form className="call-preparation" onSubmit={submit}>
          <h2>Antes de llamar</h2>
          <label htmlFor="pain-hypothesis">¿Cuál es tu hipótesis de dolor?</label>
          <textarea
            id="pain-hypothesis"
            value={hypothesis}
            onChange={(event) => setHypothesis(event.target.value)}
            placeholder="Escribe aquí tu hipótesis…"
            required
            minLength={1}
            maxLength={2000}
            rows={7}
          />
          <div className="field-assistance">
            <span>La usaremos para comparar tu enfoque al terminar. El prospecto no la verá.</span>
            <span>{hypothesis.length}/2000</span>
          </div>
          <dl className="call-settings">
            <div>
              <dt>
                <Gauge size={18} aria-hidden="true" /> Dificultad
              </dt>
              <dd>{difficultyLabels[briefing.difficulty]}</dd>
            </div>
            <div>
              <dt>
                <Clock3 size={18} aria-hidden="true" /> Tiempo
              </dt>
              <dd>{durationLabel(briefing.time_limit_seconds)}</dd>
            </div>
          </dl>
          <label className="coach-toggle">
            <input
              type="checkbox"
              checked={coachEnabled}
              onChange={(event) => setCoachEnabled(event.target.checked)}
              disabled={start.isPending}
            />
            Coach durante la llamada
          </label>
          <p className="field-assistance">
            El coach hará una pausa ante errores concretos para que puedas reflexionar y reintentar.
          </p>
          <button className="start-call-button" disabled={start.isPending || !hypothesis.trim()}>
            <Play size={18} fill="currentColor" aria-hidden="true" />
            {start.isPending ? 'Conectando…' : 'Iniciar llamada'}
          </button>
          {start.error ? (
            <p className="form-error" role="alert">
              {start.error.message}
            </p>
          ) : null}
        </form>
      </div>
    </>
  );
}
