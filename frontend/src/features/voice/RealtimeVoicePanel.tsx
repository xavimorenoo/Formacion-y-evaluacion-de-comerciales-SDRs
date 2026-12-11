import { useEffect, useState, type RefObject } from 'react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { Mic, MicOff } from 'lucide-react';
import type { SimulationSession } from '../simulations/types';
import { LiveVoiceCall } from './live';
import type { LiveVoiceState } from './types';

interface RealtimeVoicePanelProps {
  client: SupabaseClient;
  organization: string;
  simulation: string;
  callRef: RefObject<LiveVoiceCall | null>;
  disabled: boolean;
  onState: (state: LiveVoiceState) => void;
  onSession: (session: SimulationSession) => void;
  onFallback: (message: string) => void;
}

export function RealtimeVoicePanel({
  client,
  organization,
  simulation,
  callRef,
  disabled,
  onState,
  onSession,
  onFallback,
}: RealtimeVoicePanelProps) {
  const [started, setStarted] = useState(false);
  const [muted, setMuted] = useState(false);
  useEffect(
    () => () => {
      callRef.current?.close();
      callRef.current = null;
    },
    [callRef],
  );

  function start() {
    if (callRef.current) return;
    const voice = new LiveVoiceCall({
      state: onState,
      session: onSession,
      error: onFallback,
    });
    callRef.current = voice;
    setStarted(true);
    void voice.open(client, organization, simulation);
  }

  function mute() {
    if (!callRef.current) return;
    const next = !muted;
    callRef.current.mute(next);
    setMuted(next);
  }

  return started ? (
    <button
      className="practice-call-mode"
      type="button"
      disabled={disabled}
      aria-pressed={muted}
      onClick={mute}
    >
      <MicOff size={19} aria-hidden="true" />
      {muted ? 'Activar micrófono' : 'Silenciar'}
    </button>
  ) : (
    <button className="practice-call-mode" type="button" disabled={disabled} onClick={start}>
      <Mic size={19} aria-hidden="true" />
      Activar micrófono
    </button>
  );
}
