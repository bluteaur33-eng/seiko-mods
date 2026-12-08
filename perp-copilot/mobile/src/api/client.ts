/**
 * API client. The access token lives only in memory; the refresh token is kept in the
 * device secure enclave/keystore (expo-secure-store, this-device-only, unlocked-only).
 * Refresh tokens rotate on every use: a stolen old token is useless.
 */
import * as SecureStore from 'expo-secure-store';
import Constants from 'expo-constants';

const REFRESH_KEY = 'pc.refresh';
const SERVER_KEY = 'pc.server';
const USER_KEY = 'pc.username';
const STORE_OPTS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

let accessToken: string | null = null;
let accessExp = 0;
let baseUrl: string | null = null;
let refreshing: Promise<boolean> | null = null;
let onAuthLost: (() => void) | null = null;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function setAuthLostHandler(fn: () => void) {
  onAuthLost = fn;
}

export async function getServer(): Promise<string> {
  if (baseUrl) return baseUrl;
  const stored = await SecureStore.getItemAsync(SERVER_KEY, STORE_OPTS);
  const fromBuild = process.env.EXPO_PUBLIC_API_URL || (Constants.expoConfig?.extra?.apiUrl as string) || '';
  const url = (stored || fromBuild).replace(/\/+$/, '');
  baseUrl = url;
  return url;
}

export async function setServer(url: string) {
  const clean = url.trim().replace(/\/+$/, '');
  if (!/^https:\/\//.test(clean) && !/^http:\/\/(localhost|127\.0\.0\.1|192\.168\.|10\.)/.test(clean)) {
    throw new Error('Le serveur doit utiliser HTTPS (HTTP accepté uniquement en réseau local de développement).');
  }
  baseUrl = clean;
  await SecureStore.setItemAsync(SERVER_KEY, clean, STORE_OPTS);
}

export async function getSavedUsername() {
  return SecureStore.getItemAsync(USER_KEY, STORE_OPTS);
}

export async function hasRefreshToken(): Promise<boolean> {
  return !!(await SecureStore.getItemAsync(REFRESH_KEY, STORE_OPTS));
}

type TokenOut = { access_token: string; access_expires_at: string; refresh_token: string; session_id: string };

async function storeTokens(t: TokenOut) {
  accessToken = t.access_token;
  accessExp = Date.parse(t.access_expires_at);
  await SecureStore.setItemAsync(REFRESH_KEY, t.refresh_token, STORE_OPTS);
}

export async function login(username: string, password: string, totp: string | undefined, deviceName: string) {
  const server = await getServer();
  const r = await fetch(`${server}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password, totp: totp || null, device_name: deviceName }),
  });
  if (!r.ok) {
    const msg = r.status === 423 ? 'Compte temporairement verrouillé' : r.status === 429 ? 'Trop de tentatives' : 'Identifiants invalides';
    throw new ApiError(r.status, msg);
  }
  await storeTokens(await r.json());
  await SecureStore.setItemAsync(USER_KEY, username, STORE_OPTS);
}

/** Exchange the stored refresh token for a new pair. Returns false if the session is dead. */
export function refresh(): Promise<boolean> {
  if (refreshing) return refreshing;
  refreshing = (async () => {
    try {
      const rt = await SecureStore.getItemAsync(REFRESH_KEY, STORE_OPTS);
      if (!rt) return false;
      const server = await getServer();
      const r = await fetch(`${server}/api/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: rt }),
      });
      if (r.status === 401) {
        await clearLocal();
        return false;
      }
      if (!r.ok) throw new ApiError(r.status, 'refresh failed');
      await storeTokens(await r.json());
      return true;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

export async function clearLocal() {
  accessToken = null;
  accessExp = 0;
  await SecureStore.deleteItemAsync(REFRESH_KEY, STORE_OPTS);
}

/** Forget the in-memory access token (app locked): a biometric unlock is needed to refresh. */
export function dropAccessToken() {
  accessToken = null;
  accessExp = 0;
}

export async function getAccessToken(): Promise<string | null> {
  if (accessToken && Date.now() < accessExp - 30_000) return accessToken;
  return (await refresh()) ? accessToken : null;
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const server = await getServer();
  if (!server) throw new ApiError(0, 'Serveur non configuré');
  for (let attempt = 0; attempt < 2; attempt++) {
    const tok = await getAccessToken();
    if (!tok) {
      onAuthLost?.();
      throw new ApiError(401, 'Session expirée');
    }
    const r = await fetch(`${server}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(init.headers || {}), Authorization: `Bearer ${tok}` },
    });
    if (r.status === 401 && attempt === 0) {
      accessToken = null; // force a refresh then retry once
      continue;
    }
    if (!r.ok) {
      let detail = `HTTP ${r.status}`;
      try {
        const j = await r.json();
        detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
      } catch {}
      if (r.status === 401) onAuthLost?.();
      throw new ApiError(r.status, detail);
    }
    return (await r.json()) as T;
  }
  throw new ApiError(401, 'Session expirée');
}

export async function logout() {
  try {
    await api('/api/auth/logout', { method: 'POST' });
  } catch {}
  await clearLocal();
}

export async function wsUrl(): Promise<string> {
  return (await getServer()).replace(/^http/, 'ws') + '/ws/live';
}
