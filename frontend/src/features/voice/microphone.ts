import type { RecordingDevice } from './types';

export async function openMicrophone(): Promise<RecordingDevice> {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
    throw new Error('Este navegador no permite grabar aquí. Usa HTTPS o continúa por texto.');
  const mime = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find((value) =>
    MediaRecorder.isTypeSupported(value),
  );
  if (!mime)
    throw new Error('El formato de audio del navegador no es compatible. Continúa por texto.');
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true },
    video: false,
  });
  try {
    return new BrowserMicrophone(stream, mime);
  } catch (error) {
    stream.getTracks().forEach((track) => track.stop());
    throw error;
  }
}

class BrowserMicrophone implements RecordingDevice {
  private recorder: MediaRecorder;
  private context: AudioContext | null = null;
  private timer?: number;
  private meter?: number;
  private runningSince = 0;
  private captured = 0;
  private muted = false;
  private disposed = false;
  readonly mimeType: string;

  constructor(
    private stream: MediaStream,
    mime: string,
  ) {
    this.recorder = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 96_000 });
    this.mimeType = this.recorder.mimeType;
  }

  start(
    chunk: (value: Blob) => void,
    stopped: (duration: number) => void,
    level: (value: number) => void,
    failed: () => void,
  ) {
    this.runningSince = performance.now();
    this.recorder.ondataavailable = (event) => {
      if (!this.disposed && event.data.size) chunk(event.data);
    };
    this.recorder.onstop = () => {
      if (!this.disposed) stopped(Math.min(30_000, Math.round(this.elapsed())));
    };
    this.recorder.onerror = failed;
    this.recorder.start(350);
    this.timer = window.setTimeout(() => this.finish(), 30_000);
    if (window.AudioContext) {
      this.context = new AudioContext();
      const source = this.context.createMediaStreamSource(this.stream);
      const analyser = this.context.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      void this.context.resume().catch(() => undefined);
      this.meter = window.setInterval(() => {
        analyser.getByteTimeDomainData(samples);
        const peak = Math.max(...samples.map((value) => Math.abs(value - 128))) / 128;
        level(this.muted ? 0 : peak);
      }, 150);
    }
  }

  private elapsed() {
    return this.captured + (this.muted ? 0 : performance.now() - this.runningSince);
  }

  mute(value: boolean) {
    if (this.disposed || this.muted === value) return;
    if (value) {
      this.captured = this.elapsed();
      this.recorder.pause();
    } else {
      this.runningSince = performance.now();
      this.recorder.resume();
    }
    this.muted = value;
    this.stream.getAudioTracks().forEach((track) => {
      track.enabled = !value;
    });
  }

  finish() {
    if (this.timer) window.clearTimeout(this.timer);
    if (this.recorder.state !== 'inactive') this.recorder.stop();
    this.stream.getTracks().forEach((track) => track.stop());
  }

  dispose() {
    this.disposed = true;
    if (this.timer) window.clearTimeout(this.timer);
    if (this.meter) window.clearInterval(this.meter);
    this.recorder.ondataavailable = null;
    this.recorder.onstop = null;
    this.recorder.onerror = null;
    this.finish();
    if (this.context) void this.context.close().catch(() => undefined);
  }
}
