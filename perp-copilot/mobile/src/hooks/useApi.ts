import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { api, getAccessToken, wsUrl } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';

/** Fetch `path` and refresh every `intervalMs` while the app is unlocked and in foreground. */
export function usePoll<T>(path: string | null, intervalMs = 15_000) {
  const { state } = useAuth();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const alive = useRef(true);

  const load = useCallback(async () => {
    if (!path || state !== 'unlocked') return;
    try {
      const d = await api<T>(path);
      if (alive.current) {
        setData(d);
        setError(null);
      }
    } catch (e: any) {
      if (alive.current) setError(e?.message ?? 'Erreur réseau');
    } finally {
      if (alive.current) setLoading(false);
    }
  }, [path, state]);

  useEffect(() => {
    alive.current = true;
    load();
    const t = setInterval(() => {
      if (AppState.currentState === 'active') load();
    }, intervalMs);
    return () => {
      alive.current = false;
      clearInterval(t);
    };
  }, [load, intervalMs]);

  return { data, error, loading, reload: load };
}

/** Live events from the backend WebSocket (ticks, analysis updates, alerts). */
export function useLive(onMessage: (m: any) => void) {
  const { state } = useAuth();
  const cb = useRef(onMessage);
  cb.current = onMessage;

  useEffect(() => {
    if (state !== 'unlocked') return;
    let ws: WebSocket | null = null;
    let stop = false;
    let retry: ReturnType<typeof setTimeout> | null = null;
    const connect = async () => {
      const tok = await getAccessToken();
      if (!tok || stop) return;
      ws = new WebSocket(await wsUrl());
      ws.onopen = () => ws?.send(JSON.stringify({ token: tok })); // token never in the URL
      ws.onmessage = (e) => {
        try {
          cb.current(JSON.parse(String(e.data)));
        } catch {}
      };
      ws.onclose = () => {
        if (!stop) retry = setTimeout(connect, 3000);
      };
    };
    connect();
    return () => {
      stop = true;
      if (retry) clearTimeout(retry);
      ws?.close();
    };
  }, [state]);
}
