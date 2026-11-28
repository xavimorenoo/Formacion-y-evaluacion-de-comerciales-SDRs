import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { ApiError } from '../../shared/api/client';
import { Brand } from '../../shared/ui/Brand';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { ConversationReview } from '../reports/ConversationReview';
import { CoachReview, LearningReview } from '../reports/LearningReview';
import { ScoreSummary } from '../reports/ScoreSummary';
import { StateChart } from '../reports/StateChart';
import type { Report, Selection } from '../reports/types';
import { learningKey, replay, revokeReplay } from './api';
import { MomentComposer } from './MomentComposer';
import '../reports/report.css';
import './learning.css';

export function ReplayPage() {
  const { organizationId = '', replayId = '' } = useParams();
  const location = useLocation();
  const { session } = useAuth();
  if (!session)
    return (
      <Navigate
        to="/login"
        replace
        state={{ replayReturnTo: location.pathname + location.search }}
      />
    );
  return (
    <ReplayContent
      key={`${session.user.id}/${organizationId}/${replayId}`}
      org={organizationId}
      id={replayId}
    />
  );
}

function ReplayContent({ org, id }: { org: string; id: string }) {
  const { client, session } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const target = params.get('turn');
  const [selection, setSelection] = useState<Selection | null>(() =>
    target ? { turnId: target } : null,
  );
  const [marked, setMarked] = useState<Report['turns'][number] | null>(null);
  const [notice, setNotice] = useState('');
  const [search, setSearch] = useState('');
  const [speaker, setSpeaker] = useState('all');
  const query = useQuery({
    queryKey: [...learningKey(session?.user.id ?? '', org), 'replay', id],
    queryFn: ({ signal }) => replay(client, org, id, signal),
    gcTime: 0,
    retry: (count, error) =>
      !(error instanceof ApiError && [401, 403, 404].includes(error.status)) && count < 1,
    refetchInterval: 10_000,
  });
  const revoke = useMutation({
    mutationFn: () => revokeReplay(client, org, id),
    onSuccess: () => void navigate('/app/learning'),
  });
  function select(value: Selection) {
    setSearch('');
    setSpeaker('all');
    setSelection(value);
    requestAnimationFrame(() => {
      const node = document.getElementById(`report-turn-${value.turnId}`);
      node?.scrollIntoView({ block: 'center' });
      node?.focus({ preventScroll: true });
    });
  }
  const hasTarget = Boolean(target && query.data?.report.turns.some((turn) => turn.id === target));
  useEffect(() => {
    if (target && hasTarget) {
      requestAnimationFrame(() => {
        document.getElementById(`report-turn-${target}`)?.scrollIntoView({ block: 'center' });
      });
    }
  }, [target, hasTarget]);
  useEffect(() => {
    if (marked) document.querySelector('.moment-composer')?.scrollIntoView({ block: 'center' });
  }, [marked]);
  const detail = query.data;
  return (
    <main className="report-page">
      <title>Pein · Replay compartido</title>
      <header className="report-bar">
        <Brand to="/app" />
        <Link to="/app/learning">Volver a la biblioteca</Link>
      </header>
      {query.error ? (
        <ErrorState
          title="Replay no disponible"
          description={query.error.message}
          retry={() => void query.refetch()}
        />
      ) : !detail ? (
        <LoadingState label="Abriendo replay…" />
      ) : (
        <>
          <header className="report-heading">
            <p className="report-eyebrow">Replay interno · Solo lectura</p>
            <h1>{detail.replay.title}</h1>
            <p>
              Llamada de {detail.replay.participant_name} · {detail.report.scenario_title} · Versión{' '}
              {detail.report.scenario_version}
            </p>
            <p className="report-note">
              Copia compartida el {new Date(detail.replay.published_at).toLocaleDateString('es')}.
              Conserva lo disponible al publicarla y no incluye audio.
            </p>
          </header>
          <nav className="report-navigation" aria-label="Secciones del replay">
            <a href="#report-summary">Resultado</a>
            <a href="#report-conversation">Conversación</a>
            <a href="#report-coach">Coach</a>
          </nav>
          {detail.can_publish ? (
            <button
              type="button"
              className="learning-withdraw"
              disabled={revoke.isPending}
              onClick={() => {
                if (window.confirm('¿Retirar este replay y sus momentos de la biblioteca?'))
                  revoke.mutate();
              }}
            >
              Retirar replay
            </button>
          ) : null}
          {revoke.error ? <p role="alert">{revoke.error.message}</p> : null}
          {detail.report.evaluation?.result ? (
            <ScoreSummary result={detail.report.evaluation.result} participantLabel="SDR" />
          ) : (
            <section id="report-summary" className="report-card">
              <h2>Evaluación no incluida</h2>
              <p>
                No había una evaluación completada al compartir esta copia. El transcript y la
                timeline están disponibles.
              </p>
            </section>
          )}
          {marked ? (
            <MomentComposer
              key={marked.id}
              detail={detail}
              turn={marked}
              onClose={() => setMarked(null)}
              onSaved={() => {
                setMarked(null);
                setNotice(
                  detail.can_publish
                    ? 'Momento publicado en la biblioteca.'
                    : 'Propuesta enviada para revisión.',
                );
              }}
            />
          ) : null}
          {notice ? (
            <p className="learning-success" role="status">
              {notice}
            </p>
          ) : null}
          <StateChart points={detail.report.state_points} onSelect={select} />
          <ConversationReview
            report={detail.report}
            selection={selection}
            onSelect={select}
            search={search}
            setSearch={setSearch}
            speaker={speaker}
            setSpeaker={setSpeaker}
            participantLabel="SDR"
            {...(detail.can_propose ? { onMark: setMarked } : {})}
          />
          <CoachReview report={detail.report} onSelect={select} />
          {detail.report.evaluation?.result ? (
            <LearningReview
              report={detail.report}
              result={detail.report.evaluation.result}
              onSelect={select}
            />
          ) : null}
        </>
      )}
    </main>
  );
}
