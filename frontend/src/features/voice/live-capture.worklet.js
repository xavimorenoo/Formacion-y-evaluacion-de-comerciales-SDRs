/* global AudioWorkletProcessor, sampleRate, registerProcessor */
// Chunk mono input as 20 ms frames at the server's 16 kHz sample rate.
const outputRate = 16000;
const frameLength = 320;

class LiveCapture extends AudioWorkletProcessor {
  elapsed = 0;
  sum = 0;
  samples = 0;
  energy = 0;
  frame = new Int16Array(frameLength);
  offset = 0;

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!channel) return true;
    for (const sample of channel) {
      this.sum += sample;
      this.samples += 1;
      this.elapsed += outputRate;
      if (this.elapsed < sampleRate) continue;
      this.elapsed -= sampleRate;
      const value = Math.max(-1, Math.min(1, this.sum / this.samples));
      this.sum = 0;
      this.samples = 0;
      this.energy += value * value;
      this.frame[this.offset++] = Math.round(value * (value < 0 ? 32768 : 32767));
      if (this.offset === frameLength) {
        this.port.postMessage(
          { audio: this.frame.buffer, rms: Math.sqrt(this.energy / frameLength) },
          [this.frame.buffer],
        );
        this.frame = new Int16Array(frameLength);
        this.offset = 0;
        this.energy = 0;
      }
    }
    return true;
  }
}

registerProcessor('pein-live-capture', LiveCapture);
