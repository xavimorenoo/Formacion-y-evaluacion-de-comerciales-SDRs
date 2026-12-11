import { expect, test } from 'vitest';
import { UtteranceCapture } from './utterance';

const frame = (rms: number) => ({ rms, audio: new ArrayBuffer(640) });

test('requires sustained speech and waits longer for a short interjection', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 10; count += 1) capture.append(frame(0.002));
  expect(capture.append(frame(0.2))).toEqual({});
  expect(capture.append(frame(0.002))).toEqual({});
  for (let count = 0; count < 4; count += 1) expect(capture.append(frame(0.08))).toEqual({});
  expect(capture.append(frame(0.08))).toEqual({ started: true });
  for (let count = 0; count < 29; count += 1) expect(capture.append(frame(0.002))).toEqual({});
  expect(capture.append(frame(0.002)).finished).toHaveLength(14);
  expect(capture.append(frame(0.002))).toEqual({});
});

test('holds a short mid-phrase pause and ends established speech after 320 ms of quiet', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 20; count += 1) capture.append(frame(0.08));
  for (let count = 0; count < 15; count += 1) expect(capture.append(frame(0.002))).toEqual({});
  for (let count = 0; count < 50; count += 1) expect(capture.append(frame(0.08))).toEqual({});

  const pause = Array.from({ length: 15 }, () => frame(0.002));
  for (const sample of pause) expect(capture.append(sample)).toEqual({});
  const { finished } = capture.append(frame(0.002));
  expect(finished).toHaveLength(89);
  for (const [index, sample] of pause.slice(0, 4).entries())
    expect(finished?.at(index - 4)).toBe(sample.audio);
});

test('keeps a greeting and its question in one turn across a 560 ms pause', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 50; count += 1) capture.append(frame(0.08));
  for (let count = 0; count < 28; count += 1) expect(capture.append(frame(0.002))).toEqual({});
  for (let count = 0; count < 65; count += 1) expect(capture.append(frame(0.08))).toEqual({});
  for (let count = 0; count < 15; count += 1) expect(capture.append(frame(0.002))).toEqual({});
  expect(capture.append(frame(0.002)).finished).toHaveLength(147);
});

test('keeps faint trailing audio before trimming the clearly quiet tail', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 16; count += 1) capture.append(frame(0.08));
  const faint = Array.from({ length: 16 }, () => frame(0.01));
  for (const sample of faint) expect(capture.append(sample)).toEqual({});
  for (let count = 0; count < 13; count += 1) expect(capture.append(frame(0.002))).toEqual({});
  const { finished } = capture.append(frame(0.002));
  expect(finished).toHaveLength(36);
  for (const [index, sample] of faint.entries()) expect(finished?.[index + 16]).toBe(sample.audio);
});

test('clearing a muted microphone discards a pending utterance', () => {
  const capture = new UtteranceCapture();
  for (let count = 0; count < 5; count += 1) capture.append(frame(0.08));
  capture.clear();
  for (let count = 0; count < 50; count += 1) expect(capture.append(frame(0.002))).toEqual({});
});
