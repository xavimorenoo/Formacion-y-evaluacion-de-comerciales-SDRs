import { useCallback, useEffect, useRef, useState } from 'react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { realtimeUrl } from './api';
import type { SimulationSession } from './types';

export type ConnectionState = 'connecting' | 'connected' | 'reconnecting' | 'offline';

interface RealtimeMessage {
  type: 'ready' | 'session' | 'error' | 'pong';
  session?: SimulationSession;
  detail?: string;
  code?: string;
}

interface PendingTurn {
  type: 'turn';
  command_id: string;
  expected_revision: number;
  text: string;
  voice_capture_id?: string;
}

export function useSimulationRealtime(
  client: SupabaseClient,
  organizationId: string,
  simulationId: string,
  enabled: boolean,
  onSession: (session: SimulationSession, awaitingTurn: boolean) => void,
  onError: (text: string | null, captureId: string | null) => void,
) {
  const socketRef = useRef<WebSocket | null>(null);
  const pendingRef = useRef<PendingTurn | null>(null);
  const callbackRef = useRef(onSession);
  const errorCallbackRef = useRef(onError);
  const retryRef = useRef(0);
  const [state, setState] = useState<ConnectionState>(enabled ? 'connecting' : 'offline');
  const [error, setError] = useState('');

  useEffect(() => {
    callbackRef.current = onSession;
  }, [onSession]);

  useEffect(() => {
    errorCallbackRef.current = onError;
  }, [onError]);

  useEffect(() => {
    if (!enabled) return;
    let active = true;
    let retryTimer: number | undefined;
    let pingTimer: number | undefined;
    let syncTimer: number | undefined;

    function syncLater(socket: WebSocket) {
      if (syncTimer) window.clearTimeout(syncTimer);
      syncTimer = window.setTimeout(() => {
        if (active && socket.readyState === WebSocket.OPEN)
          socket.send(JSON.stringify({ type: 'sync' }));
      }, 1000);
    }

    async function connect() {
      setState(retryRef.current ? 'reconnecting' : 'connecting');
      const { data, error: sessionError } = await client.auth.getSession();
      if (!active) return;
      if (sessionError || !data.session) {
        setError('La sesión ha terminado. Vuelve a entrar.');
        setState('offline');
        return;
      }
      const socket = new WebSocket(realtimeUrl(organizationId, simulationId));
      socketRef.current = socket;
      socket.addEventListener('open', () => {
        socket.send(
          JSON.stringify({ type: 'authenticate', access_token: data.session?.access_token }),
        );
      });
      socket.addEventListener('message', (event) => {
        const message = parseMessage(event.data);
        if (!message) return;
        if (message.type === 'ready' || message.type === 'session') {
          if (!message.session) return;
          const pending = pendingRef.current;
          const awaitingTurn = Boolean(
            pending &&
            message.session.status === 'RUNNING' &&
            message.session.revision === pending.expected_revision,
          );
          if (pending && !awaitingTurn) pendingRef.current = null;
          if (pending && awaitingTurn && message.type === 'ready') {
            if (message.session.clock_paused_at) syncLater(socket);
            else socket.send(JSON.stringify(pending));
          }
          retryRef.current = 0;
          setError('');
          setState('connected');
          callbackRef.current(message.session, awaitingTurn);
          return;
        }
        if (message.type === 'error') {
          if (message.code === 'turn_in_progress' && pendingRef.current) {
            syncLater(socket);
            return;
          }
          if (message.session) callbackRef.current(message.session, false);
          setError(message.detail ?? 'No se pudo enviar el turno.');
          errorCallbackRef.current(
            pendingRef.current?.text ?? null,
            pendingRef.current?.voice_capture_id ?? null,
          );
          pendingRef.current = null;
        }
      });
      socket.addEventListener('close', () => {
        if (!active) return;
        if (pingTimer) window.clearInterval(pingTimer);
        if (syncTimer) window.clearTimeout(syncTimer);
        retryRef.current += 1;
        const delay = Math.min(1000 * 2 ** (retryRef.current - 1), 8000);
        setState('reconnecting');
        retryTimer = window.setTimeout(() => void connect(), delay);
      });
      socket.addEventListener('error', () => socket.close());
      if (pingTimer) window.clearInterval(pingTimer);
      if (syncTimer) window.clearTimeout(syncTimer);
      pingTimer = window.setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: 'ping' }));
      }, 25_000);
    }

    void connect();
    return () => {
      active = false;
      if (retryTimer) window.clearTimeout(retryTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      if (syncTimer) window.clearTimeout(syncTimer);
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [client, enabled, organizationId, simulationId]);

  const send = useCallback(
    (text: string, expectedRevision: number, captureId: string | null = null) => {
      const socket = socketRef.current;
      if (
        !socket ||
        socket.readyState !== WebSocket.OPEN ||
        state !== 'connected' ||
        pendingRef.current
      )
        return false;
      setError('');
      const command: PendingTurn = {
        type: 'turn',
        command_id: crypto.randomUUID(),
        expected_revision: expectedRevision,
        text,
        ...(captureId ? { voice_capture_id: captureId } : {}),
      };
      pendingRef.current = command;
      socket.send(JSON.stringify(command));
      return true;
    },
    [state],
  );

  const sync = useCallback(() => {
    const socket = socketRef.current;
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: 'sync' }));
  }, []);
  return { state: enabled ? state : 'offline', error, send, sync };
}

function parseMessage(value: unknown): RealtimeMessage | null {
  if (typeof value !== 'string') return null;
  try {
    const parsed: unknown = JSON.parse(value);
    if (!parsed || typeof parsed !== 'object' || !('type' in parsed)) return null;
    const type = (parsed as { type: unknown }).type;
    if (!['ready', 'session', 'error', 'pong'].includes(String(type))) return null;
    return parsed as RealtimeMessage;
  } catch {
    return null;
  }
}
