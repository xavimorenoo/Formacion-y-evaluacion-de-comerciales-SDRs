const START_FRAMES = 5;
const PREROLL_FRAMES = 10;
const ESTABLISHED_SPEECH_FRAMES = 45;
const ESTABLISHED_BODY_FRAMES = 60;
const QUIET_END_FRAMES = 16;
const UNCERTAIN_END_FRAMES = 28;
const INITIAL_END_FRAMES = 30;
const TRAILING_FRAMES = 4;
const MAX_FRAMES = 1490;

export type AudioFrame = { audio: ArrayBuffer; rms: number };

/** Automatic speech boundaries, running on 20 ms PCM frames. */
export class UtteranceCapture {
  private preroll: ArrayBuffer[] = [];
  private speech: ArrayBuffer[] | null = null;
  private consecutiveSpeech = 0;
  private consecutiveSilence = 0;
  private consecutiveQuiet = 0;
  private voicedFrames = 0;
  private speechOffset = 0;
  private noise = 0.005;

  append(frame: AudioFrame): { started?: true; finished?: ArrayBuffer[] } {
    const audible = frame.rms >= Math.max(0.014, this.noise * 3);
    if (this.speech) {
      this.speech.push(frame.audio);
      if (audible) this.voicedFrames += 1;
      const quiet = frame.rms < Math.max(0.008, this.noise * 1.6);
      this.consecutiveQuiet = quiet ? this.consecutiveQuiet + 1 : 0;
      this.consecutiveSilence = audible ? 0 : this.consecutiveSilence + 1;
      // Short greetings can contain a clearly quiet gap before a second clause.
      const bodyFrames = this.speech.length - this.speechOffset - this.consecutiveQuiet;
      const established =
        this.voicedFrames >= ESTABLISHED_SPEECH_FRAMES && bodyFrames >= ESTABLISHED_BODY_FRAMES;
      const clearPause = established && this.consecutiveQuiet >= QUIET_END_FRAMES;
      const endFrames = established ? UNCERTAIN_END_FRAMES : INITIAL_END_FRAMES;
      if (!clearPause && this.consecutiveSilence < endFrames && this.speech.length < MAX_FRAMES)
        return {};
      const excessQuiet = Math.max(0, this.consecutiveQuiet - TRAILING_FRAMES);
      const finished = excessQuiet ? this.speech.slice(0, -excessQuiet) : this.speech;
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
    this.voicedFrames = this.consecutiveSpeech;
    this.speechOffset = this.speech.length - this.consecutiveSpeech;
    return { started: true };
  }

  clear() {
    this.preroll = [];
    this.speech = null;
    this.consecutiveSpeech = 0;
    this.consecutiveSilence = 0;
    this.consecutiveQuiet = 0;
    this.voicedFrames = 0;
    this.speechOffset = 0;
  }
}
