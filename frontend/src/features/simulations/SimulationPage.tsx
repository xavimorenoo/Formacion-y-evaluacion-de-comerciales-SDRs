import { lazy, Suspense, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ArrowLeft, Mic, PhoneOff, Send } from 'lucide-react';
import { Link, Navigate, useParams } from 'react-router';
import { Brand } from '../../shared/ui/Brand';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { ApiError } from '../../shared/api/client';
import { actOnCoach, endSimulation, getSimulation, trainingKeys } from './api';
import { CoachPanel } from './CoachPanel';
import { useSimulationRealtime, type ConnectionState } from './realtime';
import {
  outcomeLabels,
  type CoachingRequest,
  type SimulationSession,
  type SimulationTurn,
} from './types';

const VoicePanel = lazy(() =>
  import('../voice/VoicePanel').then((module) => ({ default: module.VoicePanel })),
);

const connectionLabels: Record<ConnectionState, string> = {
  connecting: 'Conectando',
  connected: 'Conectado',
  reconnecting: 'Reconectando',
  offline: 'Desconectado',
};

export function SimulationPage() {
  const { organizationId = '', simulationId = '', assessmentId = '' } = useParams();
  const { client, session: authSession } = useAuth();
  const [liveSession, setLiveSession] = useState<SimulationSession | null>(null);
  const [message, setMessage] = useState('');
  const [sending, setSending] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [voiceWaitingSince, setVoiceWaitingSince] = useState<number | null>(null);
  const [voiceCaptureId, setVoiceCaptureId] = useState<string | null>(null);
  const [waitingSince, setWaitingSince] = useState<number | null>(null);
  const [requestedCoachMode, setRequestedCoachMode] = useState<'ON' | 'OFF' | null>(null);
  const transcriptEnd = useRef<HTMLDivElement>(null);
  const coachCommand = useRef<CoachingRequest | null>(null);
  const query = useQuery({
    queryKey: trainingKeys.session(authSession?.user.id ?? '', organizationId, simulationId),
    enabled: Boolean(authSession && organizationId && simulationId),
    queryFn: ({ signal }) => getSimulation(client, organizationId, simulationId, signal),
  });
  const current = liveSession ?? query.data ?? null;
  const realtime = useSimulationRealtime(
    client,
    organizationId,
    simulationId,
    Boolean(authSession && current?.status === 'RUNNING'),
    (value, awaitingTurn) => {
      setLiveSession((previous) =>
        previous && previous.revision > value.revision ? previous : value,
      );
      setSending(awaitingTurn);
      setWaitingSince((previous) => (awaitingTurn ? (previous ?? Date.now()) : null));
    },
    (text, captureId) => {
      setSending(false);
      setWaitingSince(null);
      if (text) setMessage(text);
      setVoiceCaptureId(captureId);
    },
  );
  const ending = useMutation({
    mutationFn: () => endSimulation(client, organizationId, simulationId, current?.revision ?? 0),
    onSuccess: (value) => {
      setLiveSession(value);
      setSending(false);
      setWaitingSince(null);
    },
  });
  const coaching = useMutation({
    mutationFn: (body: CoachingRequest) => actOnCoach(client, organizationId, simulationId, body),
    onSuccess: (value, body) => {
      setVoiceCaptureId(null);
      if (body.action === 'REWIND') {
        const lastQuestion = current
          ? [...current.turns].reverse().find((turn) => turn.speaker === 'SDR')
          : undefined;
        setMessage(lastQuestion?.text ?? '');
      }
      setLiveSession((previous) =>
        previous && previous.revision > value.revision ? previous : value,
      );
      setSending(false);
      setWaitingSince(null);
      coachCommand.current = null;
      setRequestedCoachMode(null);
    },
    onError: async (error) => {
      setRequestedCoachMode(null);
      if (error instanceof ApiError && error.status === 409) {
        const refreshed = await query.refetch();
        const refreshedSession = refreshed.data;
        if (refreshedSession) {
          setLiveSession((previous) =>
            previous && previous.revision > refreshedSession.revision ? previous : refreshedSession,
          );
          coachCommand.current = null;
        }
      }
    },
  });
  function coachAction(action: CoachingRequest['action'], mode?: 'ON' | 'OFF') {
    if (!current || coaching.isPending || requestedCoachMode !== null || sending || voiceBusy)
      return;
    const interventionId = current.coach_intervention?.id ?? null;
    const previous = coachCommand.current;
    const body =
      previous &&
      previous.action === action &&
      previous.mode === (mode ?? null) &&
      previous.intervention_id === interventionId
        ? previous
        : {
            command_id: crypto.randomUUID(),
            expected_revision: current.revision,
            action,
            intervention_id: interventionId,
            mode: mode ?? null,
          };
    coachCommand.current = body;
    if (action === 'MODE' && mode) setRequestedCoachMode(mode);
    coaching.mutate(body);
  }
  useEffect(() => {
    transcriptEnd.current?.scrollIntoView({ block: 'end' });
  }, [current?.turns.length]);
  if (!authSession) return <Navigate to="/login" replace />;
  if (query.error) {
    return (
      <main className="call-loading">
        <ErrorState
          title="No hemos podido recuperar la llamada"
          description={query.error.message}
          retry={() => void query.refetch()}
        />
      </main>
    );
  }
  if (query.isPending || !current) {
    return (
      <main className="call-loading">
        <LoadingState label="Recuperando la llamada…" />
      </main>
    );
  }
  const simulation = current;
  const active = simulation.status === 'RUNNING';
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = message.trim();
    if (!text || sending || voiceBusy || coaching.isPending || !active) return;
    if (realtime.send(text, simulation.revision, voiceCaptureId)) {
      setSending(true);
      setWaitingSince(Date.now());
      setMessage('');
      setVoiceCaptureId(null);
    }
  }
  function finish() {
    if (!active || voiceBusy || ending.isPending || coaching.isPending) return;
    if (window.confirm('¿Quieres finalizar esta llamada y conservar el transcript?'))
      ending.mutate();
  }
  return (
    <main className="simulation-screen">
      <title>{`Pein · Llamada · ${simulation.scenario_title}`}</title>
      <header className="call-bar">
        <Brand to={assessmentId ? '/candidate' : '/app'} />
        <div className="call-title">
          <strong>{simulation.public_brief.company_name}</strong>
          <span>{simulation.scenario_title}</span>
        </div>
        {simulation.coach_intervention ? (
          <div className="live-connection">Pausa del coach</div>
        ) : active ? (
          <div className={`live-connection is-${realtime.state}`} role="status">
            <i aria-hidden="true" /> {connectionLabels[realtime.state]}
          </div>
        ) : (
          <div className="live-connection is-offline">Llamada finalizada</div>
        )}
        <CallTimer simulation={simulation} waitingSince={waitingSince ?? voiceWaitingSince} />
        {active && !assessmentId ? (
          <label className="coach-toggle">
            <input
              type="checkbox"
              checked={
                requestedCoachMode !== null
                  ? requestedCoachMode === 'ON'
                  : simulation.coach_mode === 'ON'
              }
              onChange={(event) => coachAction('MODE', event.target.checked ? 'ON' : 'OFF')}
              disabled={
                sending ||
                voiceBusy ||
                coaching.isPending ||
                requestedCoachMode !== null ||
                ending.isPending
              }
            />
            Coach
          </label>
        ) : null}
        {active ? (
          <button
            className="end-call-button"
            type="button"
            onClick={finish}
            disabled={ending.isPending || coaching.isPending || voiceBusy}
          >
            <PhoneOff size={18} aria-hidden="true" />
            {ending.isPending ? 'Finalizando…' : 'Finalizar llamada'}
          </button>
        ) : (
          <Link className="return-training" to={assessmentId ? '/candidate' : '/app/training'}>
            <ArrowLeft size={17} aria-hidden="true" />{' '}
            {assessmentId ? 'Mis pruebas' : 'Entrenamiento'}
          </Link>
        )}
      </header>
      <section className="call-transcript" aria-label="Transcript de la llamada" aria-live="polite">
        {simulation.provider_mode === 'fake' ? (
          <p className="call-provider-note">Modo de prueba · Respuestas simuladas</p>
        ) : null}
        {simulation.turns.length ? (
          simulation.turns.map((turn) => (
            <TranscriptTurn
              turn={turn}
              prospectName={simulation.public_brief.prospect_name}
              key={turn.id}
            />
          ))
        ) : (
          <div className="call-empty-state">
            <span aria-hidden="true">{initials(simulation.public_brief.prospect_name)}</span>
            <h1>La llamada está conectada.</h1>
            <p>
              Haz tu apertura cuando estés preparado. El prospecto responderá a tu primer turno.
            </p>
          </div>
        )}
        <div ref={transcriptEnd} />
      </section>
      {simulation.coach_intervention ? (
        <CoachPanel
          intervention={simulation.coach_intervention}
          busy={coaching.isPending}
          error={coaching.error?.message}
          onContinue={() => coachAction('CONTINUE')}
          onRetry={() => coachAction('REWIND')}
          onDisable={() => coachAction('MODE', 'OFF')}
        />
      ) : active ? (
        <form className={`call-composer${voiceEnabled ? ' is-voice' : ''}`} onSubmit={submit}>
          <div className="composer-heading">
            <label htmlFor="call-message">Tu respuesta</label>
            <span>Los turnos confirmados quedan guardados automáticamente.</span>
          </div>
          <button
            className="voice-toggle"
            type="button"
            aria-pressed={voiceEnabled}
            onClick={() => setVoiceEnabled((value) => !value)}
          >
            <Mic size={17} aria-hidden="true" />{' '}
            {voiceEnabled ? 'Continuar por texto' : 'Activar voz'}
          </button>
          {voiceEnabled ? (
            <Suspense fallback={<p role="status">Abriendo controles de voz…</p>}>
              <VoicePanel
                key={`${authSession.user.id}:${organizationId}:${simulationId}`}
                client={client}
                user={authSession.user.id}
                organization={organizationId}
                simulation={simulationId}
                revision={simulation.revision}
                available={
                  realtime.state === 'connected' &&
                  !sending &&
                  !coaching.isPending &&
                  !ending.isPending
                }
                lastProspectTurnId={
                  [...simulation.turns].reverse().find((turn) => turn.speaker === 'PROSPECT')?.id
                }
                onTranscript={(text, captureId) => {
                  setMessage(text);
                  setVoiceCaptureId(captureId);
                }}
                onBusy={setVoiceBusy}
                onWaiting={setVoiceWaitingSince}
                onSettled={realtime.sync}
              />
            </Suspense>
          ) : null}
          <div className="composer-controls">
            <div>
              <textarea
                id="call-message"
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Escribe tu respuesta…"
                maxLength={2000}
                rows={2}
                disabled={
                  sending || voiceBusy || coaching.isPending || realtime.state !== 'connected'
                }
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              <span className="composer-count">{message.length}/2000</span>
            </div>
            <button
              disabled={
                !message.trim() ||
                sending ||
                voiceBusy ||
                coaching.isPending ||
                realtime.state !== 'connected'
              }
            >
              <Send size={19} aria-hidden="true" /> {sending ? 'Enviando…' : 'Enviar'}
            </button>
          </div>
          {realtime.error || ending.error || coaching.error ? (
            <p className="composer-error" role="alert">
              {realtime.error || ending.error?.message || coaching.error?.message}
            </p>
          ) : null}
        </form>
      ) : (
        <footer className="call-result" role="status">
          <div>
            <strong>
              {simulation.outcome ? outcomeLabels[simulation.outcome] : 'Llamada finalizada'}
            </strong>
            <span>El transcript completo ha quedado guardado.</span>
          </div>
          <Link
            className="button-link"
            to={assessmentId ? '/candidate' : `/report/${organizationId}/${simulationId}`}
          >
            {assessmentId ? 'Volver a mis pruebas' : 'Ver informe'}
          </Link>
        </footer>
      )}
    </main>
  );
}

function TranscriptTurn({ turn, prospectName }: { turn: SimulationTurn; prospectName: string }) {
  const prospect = turn.speaker === 'PROSPECT';
  const label = prospect ? `${prospectName} · Prospecto` : 'Tú';
  return (
    <article className={`transcript-turn is-${turn.speaker.toLowerCase()}`}>
      <span className="turn-avatar" aria-hidden="true">
        {prospect ? initials(prospectName) : 'T'}
      </span>
      <header>
        <strong>{label}</strong>
        <time dateTime={turn.created_at}>{formatTime(turn.created_at)}</time>
      </header>
      <p>{turn.text || '…'}</p>
    </article>
  );
}

function CallTimer({
  simulation,
  waitingSince,
}: {
  simulation: SimulationSession;
  waitingSince: number | null;
}) {
  const { started_at: startedAt, ended_at: endedAt } = simulation;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (endedAt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [endedAt]);
  const seconds = useMemo(() => {
    const end = endedAt
      ? new Date(endedAt).getTime()
      : simulation.coach_pause_started_at
        ? new Date(simulation.coach_pause_started_at).getTime()
        : now;
    const pausedAt = simulation.clock_paused_at
      ? new Date(simulation.clock_paused_at).getTime()
      : waitingSince;
    const pauseUntil = simulation.clock_pause_until
      ? new Date(simulation.clock_pause_until).getTime()
      : end;
    const pause = pausedAt === null ? 0 : Math.max(0, Math.min(end, pauseUntil) - pausedAt);
    return Math.max(
      0,
      Math.floor(
        (end - new Date(startedAt).getTime() - simulation.excluded_seconds * 1000 - pause) / 1000,
      ),
    );
  }, [
    endedAt,
    now,
    startedAt,
    simulation.excluded_seconds,
    simulation.clock_paused_at,
    simulation.clock_pause_until,
    simulation.coach_pause_started_at,
    waitingSince,
  ]);
  const minutes = Math.floor(seconds / 60);
  return (
    <time
      className="call-timer"
      dateTime={`PT${seconds}S`}
      aria-label={`${minutes} minutos y ${seconds % 60} segundos`}
    >
      {String(minutes).padStart(2, '0')}:{String(seconds % 60).padStart(2, '0')}
    </time>
  );
}

function initials(name: string): string {
  return (
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || 'P'
  );
}

function formatTime(value: string): string {
  return new Intl.DateTimeFormat('es-ES', { hour: '2-digit', minute: '2-digit' }).format(
    new Date(value),
  );
}
