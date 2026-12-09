const START_FRAMES = 5;
const PREROLL_FRAMES = 10;
const END_FRAMES = 28;
const MAX_FRAMES = 1490;

export type AudioFrame = { audio: ArrayBuffer; rms: number };

/** Automatic speech boundaries, running on 20 ms PCM frames. */
export class UtteranceCapture {
  private preroll: ArrayBuffer[] = [];
  private speech: ArrayBuffer[] | null = null;
  private consecutiveSpeech = 0;
  private consecutiveSilence = 0;
  private noise = 0.005;

  append(frame: AudioFrame): { started?: true; finished?: ArrayBuffer[] } {
    const audible = frame.rms >= Math.max(0.014, this.noise * 3);
    if (this.speech) {
      this.speech.push(frame.audio);
      this.consecutiveSilence = audible ? 0 : this.consecutiveSilence + 1;
      if (this.consecutiveSilence < END_FRAMES && this.speech.length < MAX_FRAMES) return {};
      const finished = this.speech;
      this.clear();
      return { finished };
    }
    if (!audible) this.noise = this.noise * 0.95 + frame.rms * 0.05;
    if (this.preroll.length === PREROLL_FRAMES) this.preroll.shift();
    this.preroll.push(frame.audio);
    this.consecutiveSpeech = audible ? this.consecutiveSpeech + 1 : 0;
    if (this.consecutiveSpeech < START_FRAMES) return {};
    this.speech = this.preroll;
    this.preroll = [];
    return { started: true };
  }

  clear() {
    this.preroll = [];
    this.speech = null;
    this.consecutiveSpeech = 0;
    this.consecutiveSilence = 0;
  }
}
