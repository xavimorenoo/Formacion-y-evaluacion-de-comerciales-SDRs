import type { SupabaseClient } from '@supabase/supabase-js';

export interface VoiceConfig {
  stt_mode: 'fake' | 'compatible';
  tts_mode: 'fake' | 'compatible';
  max_duration_ms: number;
  max_bytes: number;
  audio_retained: false;
  realtime_enabled: boolean;
}

export type LiveVoiceState =
  'connecting' | 'listening' | 'speaking' | 'thinking' | 'buyer' | 'muted';

export const liveVoiceLabels: Record<LiveVoiceState, string> = {
  connecting: 'Conectando el micrófono',
  listening: 'El comprador está escuchando',
  speaking: 'Te estamos escuchando',
  thinking: 'El comprador está preparando su respuesta',
  buyer: 'El comprador está hablando',
  muted: 'Micrófono silenciado',
};

export interface VoiceTranscript {
  capture_id: string;
  text: string;
  duration_ms: number;
  provider_duration_ms: number | null;
  confidence: number | null;
  latency_ms: number;
  mode: 'fake' | 'compatible';
}

export type CaptureState =
  'idle' | 'starting' | 'recording' | 'muted' | 'transcribing' | 'review' | 'failed';

export interface CaptureCallbacks {
  state: (state: CaptureState) => void;
  level: (level: number) => void;
  transcript: (value: VoiceTranscript) => void;
  error: (message: string) => void;
}

export interface RecordingDevice {
  mimeType: string;
  start: (
    chunk: (value: Blob) => void,
    stopped: (duration: number) => void,
    level: (value: number) => void,
    failed: () => void,
  ) => void;
  mute: (value: boolean) => void;
  finish: () => void;
  dispose: () => void;
}

export interface VoiceTransport {
  ready: Promise<void>;
  send: (chunk: ArrayBuffer) => void;
  finish: (duration: number) => void;
  close: () => void;
}

export interface CaptureDependencies {
  microphone: () => Promise<RecordingDevice>;
  connect: (
    client: SupabaseClient,
    organization: string,
    simulation: string,
    revision: number,
    mime: string,
    callbacks: CaptureCallbacks,
  ) => Promise<VoiceTransport>;
}
