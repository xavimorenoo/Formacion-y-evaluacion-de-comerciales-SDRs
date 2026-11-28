import type { SupabaseClient } from '@supabase/supabase-js';
import { connectVoice } from './api';
import { openMicrophone } from './microphone';
import type {
  CaptureCallbacks,
  CaptureDependencies,
  RecordingDevice,
  VoiceTransport,
} from './types';

export class VoiceCapture {
  private device?: RecordingDevice;
  private transport?: VoiceTransport;
  private disposed = false;
  private queue: Promise<void> = Promise.resolve();
  private bytes = 0;
  private finished = false;
  private muted = false;

  constructor(
    private callbacks: CaptureCallbacks,
    private dependencies: CaptureDependencies = {
      microphone: openMicrophone,
      connect: connectVoice,
    },
  ) {}

  async start(client: SupabaseClient, organization: string, simulation: string, revision: number) {
    this.callbacks.state('starting');
    try {
      const device = await this.dependencies.microphone();
      if (this.disposed) {
        device.dispose();
        return;
      }
      this.device = device;
      const transport = await this.dependencies.connect(
        client,
        organization,
        simulation,
        revision,
        device.mimeType,
        {
          ...this.callbacks,
          error: (message) => this.fail(message),
          transcript: (value) => {
            this.device?.dispose();
            this.callbacks.transcript(value);
          },
        },
      );
      // Attach immediately: cancellation must also close a socket waiting for ready.
      if (this.disposed) {
        transport.close();
        void transport.ready.catch(() => undefined);
        return;
      }
      this.transport = transport;
      await transport.ready;
      if (this.disposed) return;
      device.start(
        (chunk) => this.append(chunk),
        (duration) => this.complete(duration),
        this.callbacks.level,
        () => this.fail('El micrófono dejó de grabar. Continúa por texto.'),
      );
      this.callbacks.state('recording');
    } catch (error) {
      if (this.disposed) return;
      const denied =
        error instanceof DOMException && ['NotAllowedError', 'SecurityError'].includes(error.name);
      this.fail(
        denied
          ? 'Permiso de micrófono denegado. Puedes seguir escribiendo.'
          : error instanceof DOMException
            ? 'El dispositivo de audio no está disponible en este navegador. Continúa por texto.'
            : error instanceof Error
              ? error.message
              : 'No se pudo abrir el micrófono. Continúa por texto.',
      );
    }
  }

  private append(chunk: Blob) {
    this.bytes += chunk.size;
    if (this.bytes > 4 * 1024 * 1024) {
      this.fail('La grabación supera el límite de tamaño. Continúa por texto.');
      return;
    }
    this.queue = this.queue
      .then(async () => {
        const bytes = await chunk.arrayBuffer();
        if (this.disposed) return;
        for (let offset = 0; offset < bytes.byteLength; offset += 64 * 1024)
          this.transport?.send(bytes.slice(offset, offset + 64 * 1024));
      })
      .catch((error: unknown) =>
        this.fail(error instanceof Error ? error.message : 'Se perdió la conexión de voz.'),
      );
  }

  private complete(duration: number) {
    if (this.finished || this.disposed) return;
    this.finished = true;
    this.callbacks.state('transcribing');
    void this.queue
      .then(() => {
        if (this.disposed) return;
        this.device?.dispose();
        if (duration < 250 || !this.bytes) {
          this.fail('La grabación es demasiado corta. Vuelve a grabar o usa texto.');
          return;
        }
        this.transport?.finish(duration);
      })
      .catch(() => this.fail('No se pudo enviar la grabación. Continúa por texto.'));
  }

  finish() {
    if (!this.disposed) this.device?.finish();
  }
  mute() {
    this.muted = !this.muted;
    this.device?.mute(this.muted);
    this.callbacks.state(this.muted ? 'muted' : 'recording');
  }
  cancel() {
    this.dispose();
    this.callbacks.state('idle');
  }
  dispose() {
    this.disposed = true;
    this.device?.dispose();
    this.transport?.close();
    this.callbacks.level(0);
  }
  private fail(message: string) {
    if (this.disposed) return;
    this.dispose();
    this.callbacks.error(message);
    this.callbacks.state('failed');
  }
}
