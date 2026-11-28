import { Blob as NodeBlob } from 'node:buffer';
import type { SupabaseClient } from '@supabase/supabase-js';
import { describe, expect, it, vi } from 'vitest';
import { VoiceCapture } from './capture';
import type { CaptureCallbacks, RecordingDevice, VoiceTransport } from './types';

const client = {} as SupabaseClient;
const blob = (content: string) => new NodeBlob([content]) as unknown as Blob;

function setup() {
  let chunk!: (value: Blob) => void;
  let stopped!: (duration: number) => void;
  const device: RecordingDevice = {
    mimeType: 'audio/webm',
    start: vi.fn((send, stop) => {
      chunk = send;
      stopped = stop;
    }),
    mute: vi.fn(),
    finish: vi.fn(() => stopped(1000)),
    dispose: vi.fn(),
  };
  const transport: VoiceTransport = {
    ready: Promise.resolve(),
    send: vi.fn(),
    finish: vi.fn(),
    close: vi.fn(),
  };
  const callbacks: CaptureCallbacks = {
    state: vi.fn(),
    level: vi.fn(),
    transcript: vi.fn(),
    error: vi.fn(),
  };
  const dependencies = {
    microphone: vi.fn(async () => device),
    connect: vi.fn(async () => transport),
  };
  const capture = new VoiceCapture(callbacks, dependencies);
  return {
    device,
    transport,
    callbacks,
    dependencies,
    capture,
    chunk: (value: Blob) => chunk(value),
  };
}

describe('voice capture lifecycle', () => {
  it('streams chunks before finish in order and releases the device', async () => {
    const f = setup();
    await f.capture.start(client, 'org', 'call', 1);
    f.chunk(blob('first'));
    f.chunk(blob('second'));
    await vi.waitFor(() => expect(f.transport.send).toHaveBeenCalledTimes(2));
    expect(f.transport.finish).not.toHaveBeenCalled();
    f.capture.finish();
    await vi.waitFor(() => expect(f.transport.finish).toHaveBeenCalledWith(1000));
    const calls = vi.mocked(f.transport.send).mock.calls;
    expect(calls.map(([value]) => new TextDecoder().decode(value))).toEqual(['first', 'second']);
    expect(f.device.dispose).toHaveBeenCalled();
  });

  it('splits recorder blobs into bounded frames', async () => {
    const f = setup();
    await f.capture.start(client, 'org', 'call', 1);
    f.chunk(new NodeBlob([new Uint8Array(140_000)]) as unknown as Blob);
    await vi.waitFor(() => expect(f.transport.send).toHaveBeenCalledTimes(3));
    expect(
      vi.mocked(f.transport.send).mock.calls.every(([value]) => value.byteLength <= 64 * 1024),
    ).toBe(true);
    f.capture.cancel();
  });

  it('cancellation during permission stops a late microphone without connecting', async () => {
    const f = setup();
    let permission!: (device: RecordingDevice) => void;
    f.dependencies.microphone.mockImplementation(
      () =>
        new Promise((resolve) => {
          permission = resolve;
        }),
    );
    const started = f.capture.start(client, 'org', 'call', 1);
    f.capture.cancel();
    permission(f.device);
    await started;
    expect(f.device.dispose).toHaveBeenCalled();
    expect(f.device.start).not.toHaveBeenCalled();
    expect(f.dependencies.connect).not.toHaveBeenCalled();
  });

  it('cancels authenticated ready without leaving an unhandled promise', async () => {
    const f = setup();
    let reject!: (error: Error) => void;
    f.transport.ready = new Promise((_, fail) => {
      reject = fail;
    });
    vi.mocked(f.transport.close).mockImplementation(() => reject(new Error('cancelled')));
    const started = f.capture.start(client, 'org', 'call', 1);
    await vi.waitFor(() => expect(f.dependencies.connect).toHaveBeenCalled());
    f.capture.cancel();
    await started;
    expect(f.device.dispose).toHaveBeenCalled();
    expect(f.device.start).not.toHaveBeenCalled();
    expect(f.callbacks.error).not.toHaveBeenCalled();
  });

  it('mute toggles the device and cancellation releases resources', async () => {
    const f = setup();
    await f.capture.start(client, 'org', 'call', 1);
    f.capture.mute();
    f.capture.mute();
    f.capture.cancel();
    expect(f.device.mute).toHaveBeenNthCalledWith(1, true);
    expect(f.device.mute).toHaveBeenNthCalledWith(2, false);
    expect(f.transport.close).toHaveBeenCalled();
    expect(f.callbacks.state).toHaveBeenLastCalledWith('idle');
  });

  it('denied permission gives text fallback without connecting', async () => {
    const f = setup();
    f.dependencies.microphone.mockRejectedValue(new DOMException('denied', 'NotAllowedError'));
    await f.capture.start(client, 'org', 'call', 1);
    expect(f.callbacks.error).toHaveBeenCalledWith(expect.stringContaining('denegado'));
    expect(f.dependencies.connect).not.toHaveBeenCalled();
  });

  it('excessive capture stops microphone and transport once', async () => {
    const f = setup();
    await f.capture.start(client, 'org', 'call', 1);
    f.chunk(new NodeBlob([new Uint8Array(4 * 1024 * 1024 + 1)]) as unknown as Blob);
    expect(f.callbacks.error).toHaveBeenCalledTimes(1);
    expect(f.device.dispose).toHaveBeenCalled();
    expect(f.transport.close).toHaveBeenCalled();
    expect(f.transport.send).not.toHaveBeenCalled();
  });
});
