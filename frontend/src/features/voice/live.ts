import type { SupabaseClient } from '@supabase/supabase-js';
import { apiBaseUrl } from '../../shared/config/environment';
import type { SimulationSession } from '../simulations/types';
import captureModule from './live-capture.worklet.js?url&no-inline';
import type { LiveVoiceState } from './types';
import { UtteranceCapture, type AudioFrame } from './utterance';

const unavailable = 'No se pudo mantener la voz en directo. Puedes continuar por texto.';
// Allow the server its authentication and local voice preparation windows.
const openingTimeoutMs = 45_000;

type Reply = {
  id: string;
  pcm: Uint8Array;
  received: number;
};

type Callbacks = {
  state: (state: LiveVoiceState) => void;
  session: (value: SimulationSession) => void;
  error: (message: string) => void;
};

export class LiveVoiceCall {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private microphone: MediaStreamAudioSourceNode | null = null;
  private worklet: AudioWorkletNode | null = null;
  private socket: WebSocket | null = null;
  private playback: AudioBufferSourceNode | null = null;
  private reply: Reply | null = null;
  private command: string | null = null;
  private revision = 0;
  private state: LiveVoiceState = 'connecting';
  private muted = false;
  private closed = false;
  private ready = false;
  private hangingUp = false;
  private utterance = new UtteranceCapture();
  private queuedSpeech: ArrayBuffer[] | null = null;
  private openingTimer: number | null = null;
  private keepalive: number | null = null;

  constructor(private callbacks: Callbacks) {}

  async open(client: SupabaseClient, organization: string, simulation: string) {
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
        throw new Error('Este navegador no permite la voz en directo. Continúa por texto.');
      }
      this.update('connecting');
      const context = new AudioContext();
      this.context = context;
      if (!context.audioWorklet || context.sampleRate < 16_000)
        throw new Error('Este dispositivo no admite el audio de la llamada.');
      await context.resume();
      if (this.closed) return;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      if (this.closed) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      this.stream = stream;
      stream.getAudioTracks().forEach((track) => {
        track.enabled = !this.muted;
        track.addEventListener('ended', this.onDeviceLoss, { once: true });
      });
      const [auth] = await Promise.all([
        client.auth.getSession(),
        context.audioWorklet.addModule(captureModule),
      ]);
      if (this.closed) return;
      const token = auth.data.session?.access_token;
      if (auth.error || !token) throw new Error('La sesión ha terminado. Vuelve a entrar.');

      const url = new URL(
        `${apiBaseUrl}/v1/organizations/${organization}/simulations/${simulation}/voice/live`,
        location.href,
      );
      if (url.origin !== location.origin) throw new Error(unavailable);
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
      const socket = new WebSocket(url);
      this.socket = socket;
      socket.binaryType = 'arraybuffer';
      socket.addEventListener('open', () =>
        this.send({ type: 'authenticate', access_token: token }),
      );
      socket.addEventListener('message', ({ data }) => this.receive(data));
      socket.addEventListener('error', () => this.fail(unavailable));
      socket.addEventListener('close', () => this.fail(unavailable));
      this.openingTimer = window.setTimeout(() => this.fail(unavailable), openingTimeoutMs);
      document.addEventListener('visibilitychange', this.onVisibility);
    } catch (error) {
      this.fail(
        error instanceof DOMException && error.name === 'NotAllowedError'
          ? 'El micrófono está bloqueado. Puedes continuar por texto.'
          : error instanceof Error && !(error instanceof DOMException)
            ? error.message
            : unavailable,
      );
    }
  }

  private onDeviceLoss = () => this.fail('Se ha perdido el micrófono. Continúa por texto.');

  private onVisibility = () => {
    if (document.hidden && !this.closed) {
      this.fail('Se ha pausado la voz al salir de la aplicación. Continúa por texto.');
    }
  };

  mute(value: boolean) {
    this.muted = value;
    for (const track of this.stream?.getAudioTracks() ?? []) track.enabled = !value;
    if (value) {
      this.utterance.clear();
      this.queuedSpeech = null;
      if (this.state === 'speaking' || this.state === 'listening') {
        this.update(this.command ? 'thinking' : 'muted');
      }
    } else if (this.state === 'muted') {
      this.update('listening');
    }
  }

  hangup() {
    if (!this.ready || this.closed || this.socket?.readyState !== WebSocket.OPEN) return false;
    this.hangingUp = true;
    this.mute(true);
    this.stopPlayback();
    if (this.reply) {
      this.send({ type: 'playback', command_id: this.reply.id, completed: false });
      this.reply = null;
    }
    this.stream?.getTracks().forEach((track) => track.stop());
    this.send({ type: 'hangup' });
    return true;
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    document.removeEventListener('visibilitychange', this.onVisibility);
    if (this.openingTimer !== null) window.clearTimeout(this.openingTimer);
    if (this.keepalive !== null) window.clearInterval(this.keepalive);
    if (this.socket?.readyState === WebSocket.OPEN) {
      if (this.reply) {
        this.send({ type: 'playback', command_id: this.reply.id, completed: false });
      } else if (this.ready && !this.command && !this.hangingUp) {
        this.send({ type: 'stop' });
      }
    }
    this.socket?.close();
    this.stopPlayback();
    this.worklet?.disconnect();
    this.microphone?.disconnect();
    this.stream?.getTracks().forEach((track) => track.stop());
    void this.context?.close().catch(() => undefined);
    this.utterance.clear();
    this.queuedSpeech = null;
    this.reply = null;
  }

  private update(state: LiveVoiceState) {
    this.state = state;
    this.callbacks.state(state);
  }

  private fail(detail: string) {
    if (this.closed) return;
    this.close();
    this.callbacks.error(detail);
  }

  private send(value: object) {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(value));
  }

  private startCapture() {
    const context = this.context;
    const stream = this.stream;
    if (!context || !stream) throw new Error(unavailable);
    this.microphone = context.createMediaStreamSource(stream);
    this.worklet = new AudioWorkletNode(context, 'pein-live-capture', {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [1],
    });
    this.worklet.port.onmessage = ({ data }: MessageEvent<AudioFrame>) => this.capture(data);
    // Keep the capture graph rendering. The worklet leaves its output silent.
    this.worklet.connect(context.destination);
    this.microphone.connect(this.worklet);
    this.keepalive = window.setInterval(() => this.send({ type: 'ping' }), 20_000);
  }

  private capture(frame: AudioFrame) {
    if (this.closed || this.muted || !this.ready || this.state === 'thinking') return;
    const event = this.utterance.append(frame);
    if (event.started) {
      if (this.state === 'buyer') this.interrupt();
      this.update('speaking');
    }
    if (event.finished) {
      if (this.command) {
        this.queuedSpeech = event.finished;
        this.update('thinking');
      } else {
        void this.submit(event.finished);
      }
    }
  }

  private async submit(frames: ArrayBuffer[]) {
    if (this.socket?.readyState !== WebSocket.OPEN) return this.fail(unavailable);
    const socket = this.socket;
    this.command = crypto.randomUUID();
    this.update('thinking');
    try {
      for (let index = 0; index < frames.length; index += 12) {
        const group = frames.slice(index, index + 12);
        const chunk = new Uint8Array(group.reduce((sum, frame) => sum + frame.byteLength, 0));
        let offset = 0;
        for (const frame of group) {
          chunk.set(new Uint8Array(frame), offset);
          offset += frame.byteLength;
        }
        const deadline = performance.now() + 2000;
        while (socket.bufferedAmount > 256 * 1024 && !this.closed && !this.hangingUp) {
          if (performance.now() > deadline) return this.fail(unavailable);
          await new Promise<void>((resolve) => window.setTimeout(resolve, 20));
        }
        if (this.closed || this.hangingUp) return;
        socket.send(chunk);
      }
      this.send({ type: 'turn', command_id: this.command, expected_revision: this.revision });
    } catch {
      this.fail(unavailable);
    }
  }

  private receive(raw: string | ArrayBuffer) {
    if (this.closed) return;
    try {
      if (raw instanceof ArrayBuffer) {
        if (this.hangingUp) return;
        const reply = this.reply;
        if (!reply || raw.byteLength > 8192 || reply.received + raw.byteLength > reply.pcm.length)
          throw new Error(unavailable);
        reply.pcm.set(new Uint8Array(raw), reply.received);
        reply.received += raw.byteLength;
        return;
      }

      const event = JSON.parse(raw);
      if (this.hangingUp && (event.type === 'reply' || event.type === 'reply_end')) return;
      switch (event.type) {
        case 'ready':
          if (
            this.ready ||
            event.input_sample_rate !== 16_000 ||
            !Number.isSafeInteger(event.revision)
          )
            throw new Error(unavailable);
          if (this.openingTimer !== null) window.clearTimeout(this.openingTimer);
          this.revision = event.revision;
          this.ready = true;
          this.startCapture();
          this.update(this.muted ? 'muted' : 'listening');
          break;
        case 'reply':
          if (
            !this.command ||
            event.command_id !== this.command ||
            this.reply ||
            event.mime_type !== 'audio/wav' ||
            !Number.isSafeInteger(event.byte_count) ||
            event.byte_count < 44 ||
            event.byte_count > 10 * 1024 * 1024
          )
            throw new Error(unavailable);
          this.reply = { id: event.command_id, pcm: new Uint8Array(event.byte_count), received: 0 };
          break;
        case 'reply_end':
          if (
            !this.reply ||
            event.command_id !== this.reply.id ||
            this.reply.received !== this.reply.pcm.length
          )
            throw new Error(unavailable);
          void this.play(this.reply);
          break;
        case 'session':
          this.receiveSession(event.session);
          break;
        case 'error':
          this.fail(typeof event.detail === 'string' ? event.detail : unavailable);
          break;
        case 'state':
        case 'pong':
          break;
        default:
          throw new Error(unavailable);
      }
    } catch {
      this.fail(unavailable);
    }
  }

  private receiveSession(session: SimulationSession) {
    if (
      (!this.command && !this.hangingUp) ||
      !session ||
      !Number.isSafeInteger(session.revision) ||
      session.revision < this.revision ||
      !Array.isArray(session.turns)
    )
      throw new Error(unavailable);
    this.revision = session.revision;
    this.command = null;
    this.reply = null;
    this.callbacks.session(session);
    if (session.status !== 'RUNNING') {
      this.close();
      return;
    }
    if (this.hangingUp) return;
    const queued = this.queuedSpeech;
    this.queuedSpeech = null;
    if (queued && !this.muted) {
      void this.submit(queued);
    } else if (this.state !== 'speaking') {
      this.utterance.clear();
      this.update(this.muted ? 'muted' : 'listening');
    }
  }

  private async play(reply: Reply) {
    if (!this.context) return this.fail(unavailable);
    try {
      const buffer = await this.context.decodeAudioData(reply.pcm.buffer as ArrayBuffer);
      if (this.closed || this.reply !== reply) return;
      const source = this.context.createBufferSource();
      source.buffer = buffer;
      source.connect(this.context.destination);
      source.onended = () => {
        if (this.closed || this.playback !== source) return;
        this.playback = null;
        source.disconnect();
        this.utterance.clear();
        this.update('thinking');
        this.send({ type: 'playback', command_id: reply.id, completed: true });
        this.reply = null;
      };
      this.utterance.clear();
      source.start();
      this.playback = source;
      this.update('buyer');
    } catch {
      this.fail(unavailable);
    }
  }

  private interrupt() {
    if (!this.reply) return;
    this.stopPlayback();
    this.send({ type: 'playback', command_id: this.reply.id, completed: false });
    this.reply = null;
  }

  private stopPlayback() {
    const source = this.playback;
    this.playback = null;
    if (source) {
      source.onended = null;
      source.stop();
      source.disconnect();
    }
  }
}
