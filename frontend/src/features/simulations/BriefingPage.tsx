import { useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ExternalLink, Phone } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { getBriefing, startSimulation, trainingKeys } from './api';
import { difficultyLabels, durationLabel, trainingInitials } from './types';

export function BriefingPage({
  organizationId,
  scenarioId,
  versionId,
}: {
  organizationId: string;
  scenarioId: string;
  versionId: string;
}) {
  const { client, session } = useAuth();
  const navigate = useNavigate();
  const [hypothesis, setHypothesis] = useState('');
  const [coachEnabled, setCoachEnabled] = useState(false);
  const query = useQuery({
    queryKey: trainingKeys.briefing(session?.user.id ?? '', organizationId, scenarioId, versionId),
    queryFn: ({ signal }) => getBriefing(client, organizationId, scenarioId, signal, versionId),
  });
  const start = useMutation({
    mutationFn: async ({
      byVoice,
      scenarioVersion,
    }: {
      byVoice: boolean;
      scenarioVersion: string;
    }) => {
      const simulation = await startSimulation(
        client,
        organizationId,
        scenarioVersion,
        hypothesis.trim(),
        coachEnabled ? 'ON' : 'OFF',
      );
      return { id: simulation.id, byVoice };
    },
    onSuccess: ({ id, byVoice }) =>
      navigate(`/simulation/${organizationId}/${id}${byVoice ? '?voice=1' : ''}`),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.data || !hypothesis.trim() || start.isPending) return;
    start.mutate({
      byVoice: (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'voice',
      scenarioVersion: query.data.scenario_version_id,
    });
  }

  if (query.isPending) return <LoadingState label="Cargando el briefing…" />;
  if (query.error || !query.data)
    return (
      <ErrorState
        title="No hemos podido abrir el briefing"
        description={query.error?.message ?? 'El escenario no está disponible.'}
        retry={() => void query.refetch()}
      />
    );
  const briefing = query.data;
  const brief = briefing.public_brief;
  const context = brief.context ?? [];
  const canStart = Boolean(hypothesis.trim()) && !start.isPending;
  return (
    <>
      <header className="training-prospect">
        <div className="training-prospect-portrait" aria-hidden="true">
          {trainingInitials(brief.prospect_name)}
        </div>
        <div>
          <h2>{brief.prospect_name}</h2>
          <p>{brief.prospect_role}</p>
        </div>
      </header>
      <div className="training-context">
        {brief.description && <p>{brief.description}</p>}
        {context.map((paragraph, index) => (
          <p key={index}>{paragraph}</p>
        ))}
        {!brief.description && !context.length && (
          <p>
            {brief.company_name} · {brief.sector}
          </p>
        )}
      </div>
      <section className="training-objective">
        <h2>Tu objetivo</h2>
        <p>{briefing.description}</p>
      </section>
      <form className="training-launch" onSubmit={submit}>
        <label htmlFor="pain-hypothesis">Tu hipótesis</label>
        <textarea
          id="pain-hypothesis"
          value={hypothesis}
          onChange={(event) => setHypothesis(event.target.value)}
          required
          maxLength={2000}
          placeholder="Escribe tu hipótesis de dolor antes de llamar"
          rows={3}
        />
        <div className="training-actions">
          <button type="submit" value="voice" disabled={!canStart} className="training-primary">
            <Phone size={20} aria-hidden="true" /> Practicar por voz
          </button>
          <button type="submit" value="text" disabled={!canStart} className="training-quiet">
            Practicar por texto
          </button>
        </div>
        {start.isPending && <p role="status">Conectando…</p>}
        {start.error && (
          <p className="form-error" role="alert">
            {start.error.message}
          </p>
        )}
        <details className="training-details">
          <summary>Detalles de la práctica</summary>
          <p>
            {briefing.title} · Versión {briefing.version_number} ·{' '}
            {difficultyLabels[briefing.difficulty]}
            {' · '}
            {durationLabel(briefing.time_limit_seconds)}
          </p>
          <p>
            {brief.company_name} · {brief.sector}
          </p>
          {brief.offered_product && <p>Producto a ofrecer: {brief.offered_product}</p>}
          {brief.country && <p>{brief.country}</p>}
          {brief.website && (
            <p>
              <a href={brief.website} target="_blank" rel="noreferrer">
                Sitio web de la empresa <ExternalLink size={14} aria-hidden="true" />
              </a>
            </p>
          )}
          {(brief.public_information ?? []).map((item) => (
            <p key={item.key}>
              {item.statement}{' '}
              {item.source_url && (
                <a href={item.source_url} target="_blank" rel="noreferrer">
                  Fuente
                </a>
              )}
            </p>
          ))}
          <p>
            <Link to={`/app/benchmarks/${briefing.scenario_version_id}`}>
              Ver mis intentos de esta versión
            </Link>
          </p>
          <label className="coach-toggle">
            <input
              type="checkbox"
              checked={coachEnabled}
              disabled={start.isPending}
              onChange={(event) => setCoachEnabled(event.target.checked)}
            />
            Coach durante la llamada
          </label>
        </details>
      </form>
    </>
  );
}
