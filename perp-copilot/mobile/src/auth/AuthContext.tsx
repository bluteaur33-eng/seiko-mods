/**
 * App security state machine:
 *   loading -> loggedOut | locked
 *   locked  --(Face ID / Touch ID, or password if no biometrics)--> unlocked
 *   unlocked --(background > LOCK_AFTER_BG_MS, or no interaction for IDLE_LOCK_MS)--> locked
 * When locked, the access token is dropped from memory.
 */
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AppState, PanResponder, View } from 'react-native';
import * as LocalAuthentication from 'expo-local-authentication';
import * as Api from '@/api/client';

export type AuthState = 'loading' | 'loggedOut' | 'locked' | 'unlocked';

const IDLE_LOCK_MS = 5 * 60_000;
const LOCK_AFTER_BG_MS = 30_000;

type Ctx = {
  state: AuthState;
  biometricAvailable: boolean;
  unlockWithBiometrics: () => Promise<boolean>;
  signIn: (u: string, p: string, totp?: string) => Promise<void>;
  signOut: () => Promise<void>;
  lock: () => void;
};

const AuthCtx = createContext<Ctx | null>(null);

export function useAuth() {
  const c = useContext(AuthCtx);
  if (!c) throw new Error('useAuth outside provider');
  return c;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<AuthState>('loading');
  const [bio, setBio] = useState(false);
  const lastActive = useRef(Date.now());
  const bgAt = useRef<number | null>(null);

  const lock = useCallback(() => {
    setState((s) => {
      if (s !== 'unlocked') return s;
      Api.dropAccessToken();
      return 'locked';
    });
  }, []);

  useEffect(() => {
    (async () => {
      const hw = await LocalAuthentication.hasHardwareAsync();
      const enrolled = hw && (await LocalAuthentication.isEnrolledAsync());
      setBio(!!enrolled);
      setState((await Api.hasRefreshToken()) ? 'locked' : 'loggedOut');
    })();
    Api.setAuthLostHandler(() => setState('loggedOut'));
  }, []);

  // lock when the app goes to background for too long
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'active') {
        if (bgAt.current && Date.now() - bgAt.current > LOCK_AFTER_BG_MS) lock();
        bgAt.current = null;
        lastActive.current = Date.now();
      } else {
        bgAt.current = Date.now();
      }
    });
    return () => sub.remove();
  }, [lock]);

  // lock after inactivity
  useEffect(() => {
    const t = setInterval(() => {
      if (Date.now() - lastActive.current > IDLE_LOCK_MS) lock();
    }, 15_000);
    return () => clearInterval(t);
  }, [lock]);

  const unlockWithBiometrics = useCallback(async () => {
    const r = await LocalAuthentication.authenticateAsync({
      promptMessage: 'Déverrouiller Perp Copilot',
      cancelLabel: 'Annuler',
      disableDeviceFallback: false,
    });
    if (!r.success) return false;
    const ok = await Api.refresh(); // server-side check: session must still be valid
    lastActive.current = Date.now();
    setState(ok ? 'unlocked' : 'loggedOut');
    return ok;
  }, []);

  const signIn = useCallback(async (u: string, p: string, totp?: string) => {
    await Api.login(u, p, totp, 'mobile');
    lastActive.current = Date.now();
    setState('unlocked');
  }, []);

  const signOut = useCallback(async () => {
    await Api.logout();
    setState('loggedOut');
  }, []);

  // any touch counts as activity (capture phase, never blocks the touch)
  const pan = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponderCapture: () => {
          lastActive.current = Date.now();
          return false;
        },
      }),
    [],
  );

  const value = useMemo(
    () => ({ state, biometricAvailable: bio, unlockWithBiometrics, signIn, signOut, lock }),
    [state, bio, unlockWithBiometrics, signIn, signOut, lock],
  );
  return (
    <AuthCtx.Provider value={value}>
      <View style={{ flex: 1 }} {...pan.panHandlers}>
        {children}
      </View>
    </AuthCtx.Provider>
  );
}
