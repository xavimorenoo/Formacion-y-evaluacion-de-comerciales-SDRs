import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ArrowLeft } from 'lucide-react';
import { Link, Navigate, useParams, useLocation } from 'react-router';
import { ApiError } from '../../shared/api/client';
import { Brand } from '../../shared/ui/Brand';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { benchmarkKey, getBenchmark } from '../benchmarks/api';
import { ShareReplayControls } from '../learning/ShareReplayControls';
import { outcomeLabels } from '../simulations/types';
import { getReport, getTeamReport, getHiringReport, reportKey, requestEvaluation } from './api';
import { ConversationReview } from './ConversationReview';
import { CoachReview, LearningReview } from './LearningReview';
import { ScoreSummary } from './ScoreSummary';
import { StateChart } from './StateChart';
import { lossLabels, type Selection } from './types';
import './report.css';

export function ReportPage() {
  const {
    organizationId = '',
    simulationId = '',
    participantId = '',
    assessmentId = '',
  } = useParams();
  const candidate = useLocation().pathname.startsWith('/candidate-report/');
  const { session } = useAuth();
  if (!session) return <Navigate to="/login" replace />;
  return (
    <ReportContent
      key={`${session.user.id}/${organizationId}/${simulationId}/${participantId}/${assessmentId}/${candidate}`}
      organizationId={organizationId}
      simulationId={simulationId}
      participantId={participantId}
      assessmentId={assessmentId}
      candidate={candidate}
    />
  );
}

function ReportContent({
  organizationId,
  simulationId,
  participantId,
  assessmentId,
  candidate,
}: {
  organizationId: string;
  simulationId: string;
  participantId: string;
  assessmentId: string;
  candidate: boolean;
}) {
  const { client, session } = useAuth();
  const [selection, setSelection] = useState<Selection | null>(null);
  const [search, setSearch] = useState('');
  const [speaker, setSpeaker] = useState('all');
  const query = useQuery({
    queryKey: [
      ...reportKey(session?.user.id ?? '', organizationId, simulationId, participantId),
      assessmentId,
      candidate,
    ],
    enabled: Boolean(session && organizationId && simulationId),
    queryFn: ({ signal }) =>
      assessmentId
        ? getHiringReport(client, organizationId, assessmentId, simulationId, candidate, signal)
        : participantId
          ? getTeamReport(client, organizationId, participantId, simulationId, signal)
          : getReport(client, organizationId, simulationId, signal),
    gcTime: 0,
    retry: (attempt, error) =>
      !(error instanceof ApiError && [401, 403, 404, 409].includes(error.status)) && attempt < 2,
    refetchInterval: (state) =>
      ['PENDING', 'RUNNING'].includes(state.state.data?.evaluation?.status ?? '') ? 3000 : false,
  });
  const evaluation = useMutation({
    mutationFn: () => requestEvaluation(client, organizationId, simulationId),
    onSuccess: async () => {
      await query.refetch();
    },
  });
  const report = query.data;
  const practice = !participantId && !assessmentId;
  const versionId = practice ? (report?.scenario_version_id ?? '') : '';
  const { data: practiceVersion } = useQuery({
    queryKey: [...benchmarkKey(session?.user.id ?? '', organizationId), versionId, 1],
    enabled: Boolean(query.isSuccess && session && versionId && report?.evaluation?.result),
    queryFn: ({ signal }) => getBenchmark(client, organizationId, versionId, 1, signal),
    select: (benchmark) => benchmark.version,
    gcTime: 0,
    retry: false,
  });
  const repeatUrl =
    practiceVersion?.available && practiceVersion.scenario_version_id === versionId
      ? `/app/training/${practiceVersion.scenario_id}?${new URLSearchParams({
          version: versionId,
          organization: organizationId,
        })}`
      : undefined;
  const evaluationStatus = evaluation.status;
  const { mutate } = evaluation;
  useEffect(() => {
    if (
      !participantId &&
      !assessmentId &&
      report?.evaluation === null &&
      evaluationStatus === 'idle'
    )
      mutate();
  }, [participantId, assessmentId, report?.evaluation, evaluationStatus, mutate]);

  function select(value: Selection) {
    setSearch('');
    setSpeaker('all');
    setSelection(value);
    requestAnimationFrame(() => {
      const turn = document.getElementById(`report-turn-${value.turnId}`);
      turn?.scrollIntoView?.({ block: 'center', behavior: 'instant' });
      turn?.focus({ preventScroll: true });
    });
  }
  const simulationUrl = `/simulation/${organizationId}/${simulationId}`;
  const Surface = practice ? 'div' : 'main';
  return (
    <Surface className={practice ? 'report-page practice-report' : 'report-page'}>
      <title>Pein · Informe de la llamada</title>
      {!practice ? (
        <>
          <a className="skip-link" href="#report-content">
            Saltar al informe
          </a>
          <header className="report-bar">
            <Brand to={candidate ? '/candidate' : '/app'} />
            {assessmentId ? (
              <Link to={candidate ? '/candidate' : '/app/hiring'}>
                <ArrowLeft size={16} aria-hidden="true" />{' '}
                {candidate ? 'Volver a mis pruebas' : 'Volver a selección'}
              </Link>
            ) : (
              <Link to={`/app/team/${participantId}`}>
                <ArrowLeft size={16} aria-hidden="true" /> Volver al SDR
              </Link>
            )}
          </header>
        </>
      ) : null}
      <div id="report-content">
        {query.error ? (
          <ErrorState
            title="No hemos podido abrir el informe"
            description={query.error.message}
            retry={() => void query.refetch()}
          />
        ) : query.isPending || !report ? (
          <LoadingState label="Recuperando el informe…" />
        ) : (
          <>
            <header className="report-heading">
              {practice ? (
                <>
                  <h1>Informe de práctica</h1>
                  <h2 className="practice-report-title">{report.scenario_title}</h2>
                </>
              ) : (
                <>
                  <p className="report-eyebrow">
                    Informe post-call · Versión {report.scenario_version} · Solo lectura
                  </p>
                  <h1>{report.scenario_title}</h1>
                </>
              )}
              <p>
                {report.company_name} · {report.prospect_name}
              </p>
              <div className="report-heading-meta">
                <span className="report-tag">{outcomeLabels[report.outcome]}</span>
                <time dateTime={report.ended_at}>
                  {new Intl.DateTimeFormat('es-ES', {
                    dateStyle: 'medium',
                    timeStyle: 'short',
                  }).format(new Date(report.ended_at))}
                </time>
              </div>
            </header>
            {!practice || !report.evaluation?.result ? (
              <ReportNavigation hasLearning={Boolean(report.evaluation?.result)} />
            ) : null}
            {report.evaluation?.result ? (
              <ScoreSummary
                result={report.evaluation.result}
                voice={report.voice_statistics ?? null}
                practice={practice ? { report, onSelect: select, repeatUrl } : undefined}
              />
            ) : (
              <section id="report-summary" className="report-card" aria-live="polite">
                {report.evaluation?.status === 'FAILED' ? (
                  <>
                    <h2>La evaluación no pudo completarse</h2>
                    <p>
                      Se agotaron los intentos o hubo un conflicto con las fuentes. El transcript y
                      los estados confirmados siguen disponibles.
                    </p>
                    <p className="report-note">
                      La evaluación fallida es terminal; no se muestran puntuaciones provisionales.
                    </p>
                  </>
                ) : (participantId || assessmentId) && report.evaluation === null ? (
                  <>
                    <h2>Evaluación aún no solicitada</h2>
                    <p>
                      {assessmentId
                        ? 'El manager puede solicitarla desde Selección.'
                        : 'El SDR puede solicitarla al abrir su propio informe.'}{' '}
                      La conversación y los estados confirmados ya están disponibles.
                    </p>
                    <button className="secondary-button" onClick={() => void query.refetch()}>
                      Actualizar estado
                    </button>
                  </>
                ) : evaluation.error ? (
                  <ErrorState
                    title="No hemos podido solicitar la evaluación"
                    description={evaluation.error.message}
                    retry={() => evaluation.mutate()}
                  />
                ) : (
                  <>
                    <h2>Preparando la evaluación</h2>
                    <p role="status">
                      Las puntuaciones aparecerán cuando termine el proceso. Puedes revisar la
                      conversación mientras tanto.
                    </p>
                    <button className="secondary-button" onClick={() => void query.refetch()}>
                      Actualizar estado
                    </button>
                  </>
                )}
              </section>
            )}
            {practice && report.evaluation?.result ? <ReportNavigation hasLearning /> : null}
            {report.evaluation?.result?.metrics.point_of_no_return ? (
              <section className="report-loss" aria-labelledby="loss-heading">
                <h2 id="loss-heading">Punto de no retorno</h2>
                <p>{report.evaluation.result.metrics.point_of_no_return.cause}</p>
                {report.evaluation.result.metrics.loss_reason ? (
                  <p>{lossLabels[report.evaluation.result.metrics.loss_reason]}</p>
                ) : null}
                {report.evaluation.result.metrics.point_of_no_return.turn_id ? (
                  <button
                    className="secondary-button"
                    onClick={() =>
                      select({
                        turnId: report.evaluation!.result!.metrics.point_of_no_return!.turn_id!,
                      })
                    }
                  >
                    Ver turno de pérdida
                  </button>
                ) : (
                  <p className="report-note">Sin turno asociado.</p>
                )}
              </section>
            ) : report.evaluation?.result ? (
              <p className="report-note">
                No se registró un punto de no retorno.
                {report.evaluation.result.metrics.loss_reason
                  ? ` Motivo de cierre: ${lossLabels[report.evaluation.result.metrics.loss_reason]}.`
                  : ''}
              </p>
            ) : null}
            {!assessmentId ? (
              <ShareReplayControls
                org={organizationId}
                call={simulationId}
                participant={participantId}
                title={report.scenario_title}
              />
            ) : null}
            <StateChart points={report.state_points} onSelect={select} />
            <ConversationReview
              report={report}
              selection={selection}
              onSelect={select}
              search={search}
              setSearch={setSearch}
              speaker={speaker}
              setSpeaker={setSpeaker}
            />
            <CoachReview report={report} onSelect={select} />
            {report.evaluation?.result ? (
              <LearningReview report={report} result={report.evaluation.result} onSelect={select} />
            ) : null}
            <footer className="report-footer">
              {practice ? (
                <Link className="button-link" to={simulationUrl}>
                  Volver a la llamada
                </Link>
              ) : null}
              {!assessmentId && !participantId && report.scenario_version_id ? (
                <Link className="button-link" to={`/app/benchmarks/${report.scenario_version_id}`}>
                  Ver evolución y repetir esta versión
                </Link>
              ) : null}
              <p>
                El informe refleja la rama final de esta llamada. Las puntuaciones proceden de
                turnos confirmados.
              </p>
              <Link
                className="button-link"
                to={
                  assessmentId
                    ? candidate
                      ? '/candidate'
                      : '/app/hiring'
                    : participantId
                      ? `/app/team/${participantId}`
                      : '/app/training'
                }
              >
                {assessmentId
                  ? candidate
                    ? 'Volver a la batería'
                    : 'Gestionar candidatos'
                  : participantId
                    ? 'Volver al SDR'
                    : 'Elegir otra práctica'}
              </Link>
            </footer>
          </>
        )}
      </div>
    </Surface>
  );
}

function ReportNavigation({ hasLearning }: { hasLearning: boolean }) {
  return (
    <nav className="report-navigation" aria-label="Secciones del informe">
      <a href="#report-summary">Resultado</a>
      <a href="#report-conversation">Conversación</a>
      <a href="#report-coach">Coach</a>
      {hasLearning ? <a href="#report-learning">Aprendizaje</a> : null}
    </nav>
  );
}
