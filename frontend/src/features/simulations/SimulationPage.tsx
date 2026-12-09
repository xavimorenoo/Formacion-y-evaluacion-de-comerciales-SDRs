import { lazy, Suspense, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ArrowLeft, MessageSquare, Mic, PhoneOff, Send } from 'lucide-react';
import { Link, Navigate, useParams, useSearchParams } from 'react-router';
import { Brand } from '../../shared/ui/Brand';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { ApiError } from '../../shared/api/client';
import { getVoiceConfig } from '../voice/api';
import type { LiveVoiceCall } from '../voice/live';
import { liveVoiceLabels, type LiveVoiceState } from '../voice/types';
import { actOnCoach, endSimulation, getSimulation, trainingKeys } from './api';
import { CoachPanel } from './CoachPanel';
import { useSimulationRealtime, type ConnectionState } from './realtime';
import {
  outcomeLabels,
  trainingInitials,
  type CoachingRequest,
  type SimulationSession,
  type SimulationTurn,
} from './types';
import './call-room.css';

const VoicePanel = lazy(() =>
  import('../voice/VoicePanel').then((module) => ({ default: module.VoicePanel })),
);
const RealtimeVoicePanel = lazy(() =>
  import('../voice/RealtimeVoicePanel').then((module) => ({ default: module.RealtimeVoicePanel })),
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
  const [search] = useSearchParams();
  const [voiceEnabled, setVoiceEnabled] = useState(search.get('voice') === '1');
  const [liveVoiceState, setLiveVoiceState] = useState<LiveVoiceState | null>(null);
  const [liveVoiceError, setLiveVoiceError] = useState<string | null>(null);
  const [voiceHangingUp, setVoiceHangingUp] = useState(false);
  const [conversationOpen, setConversationOpen] = useState(true);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [voiceWaitingSince, setVoiceWaitingSince] = useState<number | null>(null);
  const [voiceCaptureId, setVoiceCaptureId] = useState<string | null>(null);
  const [waitingSince, setWaitingSince] = useState<number | null>(null);
  const [requestedCoachMode, setRequestedCoachMode] = useState<'ON' | 'OFF' | null>(null);
  const transcriptEnd = useRef<HTMLDivElement>(null);
  const coachCommand = useRef<CoachingRequest | null>(null);
  const liveCall = useRef<LiveVoiceCall | null>(null);
  const query = useQuery({
    queryKey: trainingKeys.session(authSession?.user.id ?? '', organizationId, simulationId),
    enabled: Boolean(authSession && organizationId && simulationId),
    queryFn: ({ signal }) => getSimulation(client, organizationId, simulationId, signal),
  });
  const current = liveSession ?? query.data ?? null;
  const canCheckLiveVoice = Boolean(
    authSession &&
    voiceEnabled &&
    !assessmentId &&
    current?.status === 'RUNNING' &&
    current.coach_mode === 'OFF',
  );
  const voiceConfig = useQuery({
    queryKey: ['live-voice-config', authSession?.user.id, organizationId, simulationId],
    enabled: canCheckLiveVoice,
    staleTime: Infinity,
    retry: false,
    queryFn: ({ signal }) => getVoiceConfig(client, organizationId, simulationId, signal),
  });
  const checkingLiveVoice = canCheckLiveVoice && voiceConfig.isPending;
  const usingLiveVoice = canCheckLiveVoice && voiceConfig.data?.realtime_enabled === true;
  const realtime = useSimulationRealtime(
    client,
    organizationId,
    simulationId,
    Boolean(authSession && current?.status === 'RUNNING' && !usingLiveVoice && !checkingLiveVoice),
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
    mutationFn: async () => {
      try {
        return await endSimulation(client, organizationId, simulationId, current?.revision ?? 0);
      } catch (error) {
        if (!usingLiveVoice || !(error instanceof ApiError) || error.status !== 409) throw error;
        const latest = await getSimulation(client, organizationId, simulationId);
        if (latest.status !== 'RUNNING') return latest;
        return endSimulation(client, organizationId, simulationId, latest.revision);
      }
    },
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
    if (!active || voiceBusy || ending.isPending || voiceHangingUp || coaching.isPending) return;
    if (!window.confirm('¿Quieres finalizar esta llamada y conservar el transcript?')) return;
    if (liveCall.current?.hangup()) {
      setVoiceHangingUp(true);
      return;
    }
    liveCall.current?.close();
    liveCall.current = null;
    setLiveVoiceState(null);
    ending.mutate();
  }
  function switchVoiceMode() {
    setLiveVoiceError(null);
    setLiveVoiceState(null);
    setVoiceEnabled((value) => !value);
  }
  const prospect = simulation.public_brief;
  const connection = simulation.coach_intervention ? (
    <div className="live-connection">Pausa del coach</div>
  ) : checkingLiveVoice || usingLiveVoice ? (
    <div
      className={`live-connection${liveVoiceState === 'listening' ? ' is-connected' : ''}`}
      role="status"
    >
      <i aria-hidden="true" />
      {checkingLiveVoice
        ? 'Comprobando la voz en directo'
        : liveVoiceState
          ? liveVoiceLabels[liveVoiceState]
          : 'Micrófono apagado'}
    </div>
  ) : active ? (
    <div className={`live-connection is-${realtime.state}`} role="status">
      <i aria-hidden="true" /> {connectionLabels[realtime.state]}
    </div>
  ) : (
    <div className="live-connection is-offline">Llamada finalizada</div>
  );
  const timer = (
    <CallTimer simulation={simulation} waitingSince={waitingSince ?? voiceWaitingSince} />
  );
  const hangUp = active ? (
    <button
      className="end-call-button"
      type="button"
      onClick={finish}
      disabled={ending.isPending || voiceHangingUp || coaching.isPending || voiceBusy}
    >
      <PhoneOff size={18} aria-hidden="true" />
      {ending.isPending || voiceHangingUp
        ? 'Finalizando…'
        : assessmentId
          ? 'Finalizar llamada'
          : 'Colgar'}
    </button>
  ) : (
    <Link className="return-training" to={assessmentId ? '/candidate' : '/app/training'}>
      <ArrowLeft size={17} aria-hidden="true" />
      {assessmentId ? 'Mis pruebas' : 'Entrenamiento'}
    </Link>
  );
  const coachToggle = active && !assessmentId && !usingLiveVoice && !checkingLiveVoice && (
    <label className="coach-toggle">
      <input
        type="checkbox"
        checked={
          requestedCoachMode !== null ? requestedCoachMode === 'ON' : simulation.coach_mode === 'ON'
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
  );
  const transcript = (
    <section className="call-transcript" aria-label="Transcript de la llamada" aria-live="polite">
      {simulation.provider_mode === 'fake' && (
        <p className="call-provider-note">Modo de prueba · Respuestas simuladas</p>
      )}
      {simulation.turns.length ? (
        simulation.turns.map((turn) => (
          <TranscriptTurn turn={turn} prospectName={prospect.prospect_name} key={turn.id} />
        ))
      ) : (
        <p className="call-opening">Haz tu apertura cuando estés preparado.</p>
      )}
      <div ref={transcriptEnd} />
    </section>
  );

  return (
    <main className={assessmentId ? 'simulation-screen' : 'simulation-screen practice-call-screen'}>
      <title>{`Pein · Llamada · ${simulation.scenario_title}`}</title>
      {assessmentId ? (
        <>
          <header className="call-bar">
            <Brand to="/candidate" />
            <div className="call-title">
              <strong>{prospect.company_name}</strong>
              <span>{simulation.scenario_title}</span>
            </div>
            {connection}
            {timer}
            {hangUp}
          </header>
          {transcript}
        </>
      ) : (
        <>
          <header className="practice-call-bar">
            <Brand to="/app" />
            <Link
              to="/app/training"
              onClick={(event) => {
                if (active && !window.confirm('¿Volver a entrenar y dejar abierta esta práctica?'))
                  event.preventDefault();
              }}
            >
              Volver a entrenar
            </Link>
          </header>
          <div className="practice-call-content">
            <h1>{simulation.scenario_title}</h1>
            <div className="practice-call-panels">
              <section className="practice-call-room" aria-label="Interlocutor">
                <div className="practice-call-timer">{timer}</div>
                <div className="practice-call-person">
                  <div className="practice-call-avatar" aria-hidden="true">
                    {trainingInitials(prospect.prospect_name)}
                  </div>
                  <h2>{prospect.prospect_name}</h2>
                  <p>{[prospect.prospect_role, prospect.sector].filter(Boolean).join(' · ')}</p>
                  {connection}
                  <small>Comprador simulado con IA</small>
                </div>
                <div className="practice-call-controls">
                  {coachToggle}
                  {usingLiveVoice && !ending.isPending && !ending.isError && (
                    <Suspense fallback={<span role="status">Abriendo el micrófono…</span>}>
                      <RealtimeVoicePanel
                        key={`${authSession.user.id}:${organizationId}:${simulationId}`}
                        client={client}
                        organization={organizationId}
                        simulation={simulationId}
                        callRef={liveCall}
                        disabled={voiceHangingUp}
                        onState={setLiveVoiceState}
                        onSession={(value) => {
                          setLiveSession((previous) =>
                            previous && previous.revision > value.revision ? previous : value,
                          );
                          if (value.status !== 'RUNNING') setVoiceHangingUp(false);
                        }}
                        onFallback={(detail) => {
                          setLiveVoiceError(detail);
                          setLiveVoiceState(null);
                          setVoiceEnabled(false);
                          setVoiceHangingUp(false);
                        }}
                      />
                    </Suspense>
                  )}
                  {hangUp}
                  {active && (
                    <button
                      className="practice-call-mode"
                      type="button"
                      aria-pressed={voiceEnabled}
                      onClick={switchVoiceMode}
                      disabled={
                        Boolean(simulation.coach_intervention) || ending.isPending || voiceHangingUp
                      }
                    >
                      {voiceEnabled ? (
                        <MessageSquare size={19} aria-hidden="true" />
                      ) : (
                        <Mic size={19} aria-hidden="true" />
                      )}
                      {voiceEnabled ? 'Pasar a texto' : 'Activar voz'}
                    </button>
                  )}
                </div>
              </section>
              <aside className={`practice-conversation${conversationOpen ? ' is-expanded' : ''}`}>
                <header className="practice-conversation-header">
                  <h2>Conversación</h2>
                  <button
                    type="button"
                    className="practice-conversation-toggle"
                    aria-expanded={conversationOpen}
                    aria-controls="practice-conversation-body"
                    onClick={() => setConversationOpen((value) => !value)}
                  >
                    Conversación
                  </button>
                  <details className="practice-call-objective">
                    <summary>Ver objetivo</summary>
                    <p>{simulation.scenario_description}</p>
                  </details>
                </header>
                <div id="practice-conversation-body" className="practice-conversation-body">
                  {transcript}
                </div>
              </aside>
            </div>
          </div>
        </>
      )}
      {simulation.coach_intervention ? (
        <CoachPanel
          intervention={simulation.coach_intervention}
          busy={coaching.isPending}
          error={coaching.error?.message}
          onContinue={() => coachAction('CONTINUE')}
          onRetry={() => coachAction('REWIND')}
          onDisable={() => coachAction('MODE', 'OFF')}
        />
      ) : active && (usingLiveVoice || checkingLiveVoice) ? (
        <footer className="call-result">
          <div>
            <strong>Voz en directo · Piloto</strong>
            <span>
              El audio se procesa durante la llamada. Solo se guarda la conversación confirmada.
            </span>
            {ending.error && <span role="alert">{ending.error.message}</span>}
          </div>
        </footer>
      ) : active ? (
        <form className={`call-composer${voiceEnabled ? ' is-voice' : ''}`} onSubmit={submit}>
          <div className="composer-heading">
            <label htmlFor="call-message">Tu respuesta</label>
            <span>Los turnos confirmados quedan guardados automáticamente.</span>
          </div>
          {assessmentId && (
            <button
              className="voice-toggle"
              type="button"
              aria-pressed={voiceEnabled}
              onClick={() => setVoiceEnabled((value) => !value)}
            >
              <Mic size={17} aria-hidden="true" />{' '}
              {voiceEnabled ? 'Continuar por texto' : 'Activar voz'}
            </button>
          )}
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
          {liveVoiceError || realtime.error || ending.error || coaching.error ? (
            <p className="composer-error" role="alert">
              {liveVoiceError || realtime.error || ending.error?.message || coaching.error?.message}
            </p>
          ) : null}
        </form>
      ) : (
        <footer className="call-result" role="status">
          <div>
            <strong>
              {simulation.outcome ? outcomeLabels[simulation.outcome] : 'Llamada finalizada'}
            </strong>
            <span>
              {voiceConfig.data?.realtime_enabled
                ? 'La conversación confirmada ha quedado guardada.'
                : 'El transcript completo ha quedado guardado.'}
            </span>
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
        {prospect ? trainingInitials(prospectName) : 'T'}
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

function formatTime(value: string): string {
  return new Intl.DateTimeFormat('es-ES', { hour: '2-digit', minute: '2-digit' }).format(
    new Date(value),
  );
}
