import { expect, test } from 'vitest';
import { UtteranceCapture } from './utterance';

const frame = (rms: number) => ({ rms, audio: new ArrayBuffer(640) });

test('requires sustained speech and submits one utterance after a natural pause', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 10; count += 1) capture.append(frame(0.002));
  expect(capture.append(frame(0.2))).toEqual({});
  expect(capture.append(frame(0.002))).toEqual({});
  for (let count = 0; count < 4; count += 1) expect(capture.append(frame(0.08))).toEqual({});
  expect(capture.append(frame(0.08))).toEqual({ started: true });
  for (let count = 0; count < 27; count += 1) expect(capture.append(frame(0.002))).toEqual({});
  expect(capture.append(frame(0.002)).finished).toHaveLength(38);
  expect(capture.append(frame(0.002))).toEqual({});
});

test('clearing a muted microphone discards a pending utterance', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 5; count += 1) capture.append(frame(0.08));
  capture.clear();
  for (let count = 0; count < 50; count += 1) expect(capture.append(frame(0.002))).toEqual({});
});
