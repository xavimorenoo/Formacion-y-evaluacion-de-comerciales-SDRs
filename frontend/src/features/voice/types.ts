import type { SupabaseClient } from '@supabase/supabase-js';

export interface VoiceConfig {
  stt_mode: 'fake' | 'compatible';
  tts_mode: 'fake' | 'compatible';
  max_duration_ms: number;
  max_bytes: number;
  audio_retained: false;
}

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
