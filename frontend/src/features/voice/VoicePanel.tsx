import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { SupabaseClient } from '@supabase/supabase-js';
import { Mic, MicOff, Square, Volume2, X } from 'lucide-react';
import { getSpeech, getVoiceConfig } from './api';
import { VoiceCapture } from './capture';
import type { CaptureState, VoiceTranscript } from './types';
import './voice.css';

const labels: Record<CaptureState, string> = {
  idle: 'Listo para grabar',
  starting: 'Preparando micrófono…',
  recording: 'Grabando tu respuesta',
  muted: 'Micrófono silenciado',
  transcribing: 'Transcribiendo…',
  review: 'Transcripción lista para revisar',
  failed: 'Voz no disponible',
};
const captureBusy = (state: CaptureState) =>
  ['starting', 'recording', 'muted', 'transcribing'].includes(state);

export function VoicePanel({
  client,
  user,
  organization,
  simulation,
  revision,
  available,
  lastProspectTurnId,
  onTranscript,
  onBusy,
  onWaiting,
  onSettled,
}: {
  client: SupabaseClient;
  user: string;
  organization: string;
  simulation: string;
  revision: number;
  available: boolean;
  lastProspectTurnId: string | undefined;
  onTranscript: (text: string, captureId: string) => void;
  onBusy: (value: boolean) => void;
  onWaiting: (value: number | null) => void;
  onSettled: () => void;
}) {
  const [state, setState] = useState<CaptureState>('idle');
  const [level, setLevel] = useState(0);
  const [error, setError] = useState('');
  const [transcript, setTranscript] = useState<VoiceTranscript | null>(null);
  const [playback, setPlayback] = useState<'idle' | 'loading' | 'playing'>('idle');
  const capture = useRef<VoiceCapture | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const audioUrl = useRef<string | null>(null);
  const audioAbort = useRef<AbortController | null>(null);
  const playbackGeneration = useRef(0);
  const lastSeen = useRef(lastProspectTurnId);
  const callbacks = useRef(onTranscript);
  const query = useQuery({
    queryKey: ['voice-config', user, organization, simulation],
    gcTime: 0,
    retry: false,
    queryFn: ({ signal }) => getVoiceConfig(client, organization, simulation, signal),
  });
  useEffect(() => {
    callbacks.current = onTranscript;
  }, [onTranscript]);
  useEffect(() => {
    onBusy(captureBusy(state) || playback === 'loading');
  }, [state, playback, onBusy]);
  const waiting = state === 'transcribing' || playback === 'loading';
  useEffect(() => {
    onWaiting(waiting ? Date.now() : null);
    onSettled();
  }, [waiting, onWaiting, onSettled]);

  function stopAudio() {
    playbackGeneration.current += 1;
    audioAbort.current?.abort();
    if (audio.current) {
      audio.current.pause();
      audio.current.src = '';
      audio.current = null;
    }
    if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    audioUrl.current = null;
    setPlayback('idle');
  }
  const stopRef = useRef(stopAudio);
  useEffect(() => {
    stopRef.current = stopAudio;
  });
  useEffect(
    () => () => {
      capture.current?.dispose();
      stopRef.current();
      onBusy(false);
      onWaiting(null);
    },
    [onBusy, onWaiting],
  );
  useEffect(() => {
    if (!available || query.error) {
      capture.current?.cancel();
      stopRef.current();
    }
  }, [available, query.error]);

  async function play(turn: string) {
    stopAudio();
    const generation = playbackGeneration.current;
    const controller = new AbortController();
    audioAbort.current = controller;
    setPlayback('loading');
    try {
      const blob = await getSpeech(
        client,
        organization,
        simulation,
        turn,
        AbortSignal.any([controller.signal, AbortSignal.timeout(30_000)]),
      );
      if (generation !== playbackGeneration.current || controller.signal.aborted) return;
      onSettled();
      const url = URL.createObjectURL(blob);
      audioUrl.current = url;
      const element = new Audio(url);
      audio.current = element;
      element.onended = () => stopRef.current();
      element.onerror = () => {
        stopRef.current();
        setError('No se pudo reproducir. La respuesta sigue en texto.');
      };
      await element.play();
      if (generation === playbackGeneration.current) setPlayback('playing');
    } catch (reason) {
      if (controller.signal.aborted || generation !== playbackGeneration.current) return;
      stopRef.current();
      onSettled();
      setError(
        reason instanceof DOMException && reason.name === 'NotAllowedError'
          ? 'Pulsa Escuchar respuesta para permitir la reproducción.'
          : 'No se pudo reproducir el audio. Puedes continuar por texto.',
      );
    }
  }
  const playRef = useRef(play);
  useEffect(() => {
    playRef.current = play;
  });
  useEffect(() => {
    if (lastProspectTurnId && lastSeen.current !== lastProspectTurnId && query.data && available) {
      lastSeen.current = lastProspectTurnId;
      void playRef.current(lastProspectTurnId);
    }
  }, [lastProspectTurnId, query.data, available]);

  function record() {
    if (!available || captureBusy(state) || !query.data || query.error) return;
    stopAudio();
    capture.current?.dispose();
    setError('');
    setTranscript(null);
    const recorder = new VoiceCapture({
      state: setState,
      level: setLevel,
      error: setError,
      transcript: (value) => {
        setTranscript(value);
        callbacks.current(value.text, value.capture_id);
        onSettled();
      },
    });
    capture.current = recorder;
    void recorder.start(client, organization, simulation, revision);
  }

  return (
    <section className="voice-panel" aria-label="Controles de voz">
      <div className="voice-heading">
        <div>
          <strong>Conversación por voz</strong>
          <p>Graba, revisa la transcripción y envíala. El texto permanece disponible.</p>
        </div>
        <span role="status">{labels[state]}</span>
      </div>
      {query.data && !query.error ? (
        <>
          {query.data.stt_mode === 'fake' || query.data.tts_mode === 'fake' ? (
            <p className="voice-demo">
              Modo de prueba ·{' '}
              {query.data.stt_mode === 'fake' ? 'Transcripción de ejemplo fijo. ' : ''}
              {query.data.tts_mode === 'fake'
                ? 'El audio es un tono de prueba, no una voz real.'
                : ''}
            </p>
          ) : null}
          {query.data.stt_mode === 'compatible' ? (
            <p className="voice-privacy">
              El audio se enviará al proveedor configurado para transcribirlo. Pein conserva texto y
              metadatos, sin guardar la grabación.
            </p>
          ) : null}
          <div className="voice-actions">
            {!captureBusy(state) ? (
              <button type="button" onClick={record} disabled={!available}>
                <Mic size={17} aria-hidden="true" /> Grabar respuesta
              </button>
            ) : null}
            {state === 'recording' || state === 'muted' ? (
              <>
                <button
                  type="button"
                  onClick={() => capture.current?.mute()}
                  aria-pressed={state === 'muted'}
                >
                  <MicOff size={17} aria-hidden="true" />{' '}
                  {state === 'muted' ? 'Activar micrófono' : 'Silenciar micrófono'}
                </button>
                <button type="button" onClick={() => capture.current?.finish()}>
                  <Square size={16} aria-hidden="true" /> Detener y transcribir
                </button>
                <meter min={0} max={1} value={level} aria-label="Nivel del micrófono" />
              </>
            ) : null}
            {captureBusy(state) ? (
              <button
                type="button"
                className="voice-secondary"
                onClick={() => capture.current?.cancel()}
              >
                <X size={17} aria-hidden="true" /> Cancelar grabación
              </button>
            ) : null}
            {lastProspectTurnId && !captureBusy(state) ? (
              <button
                type="button"
                className="voice-secondary"
                onClick={() => (playback === 'idle' ? void play(lastProspectTurnId) : stopAudio())}
                disabled={playback === 'idle' && !available}
              >
                <Volume2 size={17} aria-hidden="true" />{' '}
                {playback === 'loading'
                  ? 'Cancelar audio'
                  : playback === 'playing'
                    ? 'Detener audio'
                    : 'Escuchar respuesta'}
              </button>
            ) : null}
          </div>
          <small>
            Hasta 30 segundos por respuesta. El micrófono se libera al detener o cancelar.
          </small>
        </>
      ) : (
        <p role="status">
          {query.error
            ? 'No podemos activar la voz. Continúa por texto.'
            : 'Comprobando acceso a voz…'}
        </p>
      )}
      {transcript && state === 'review' ? (
        <p className="voice-review">
          Revisa el texto antes de enviar. Captura: {(transcript.duration_ms / 1000).toFixed(1)} s ·
          Transcripción: {(transcript.latency_ms / 1000).toFixed(1)} s
          {transcript.confidence !== null
            ? ` · Confianza: ${Math.round(transcript.confidence * 100)} %`
            : ' · Confianza no disponible'}
        </p>
      ) : null}
      {playback !== 'idle' ? (
        <p role="status">
          {playback === 'loading' ? 'Preparando audio del prospecto…' : 'Reproduciendo respuesta…'}
        </p>
      ) : null}
      {error ? (
        <p className="composer-error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}
