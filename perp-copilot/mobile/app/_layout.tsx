import { useEffect } from 'react';
import { Stack, router } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import * as Notifications from 'expo-notifications';
import { AuthProvider, useAuth } from '@/auth/AuthContext';
import { LockScreen } from '@/components/LockScreen';
import { Loading } from '@/components/ui';
import { colors } from '@/theme';
import '@/lib/push';

function Gate() {
  const { state } = useAuth();

  useEffect(() => {
    if (state === 'loggedOut') router.replace('/login');
  }, [state]);

  // tapping a notification opens the alerts tab (details are only fetched after unlock)
  useEffect(() => {
    const sub = Notifications.addNotificationResponseReceivedListener(() => router.push('/(tabs)/alerts'));
    return () => sub.remove();
  }, []);

  if (state === 'loading') return <Loading />;
  return (
    <>
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.bg },
          headerTintColor: colors.text,
          contentStyle: { backgroundColor: colors.bg },
          headerBackTitle: 'Retour',
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="login" options={{ headerShown: false, gestureEnabled: false }} />
        <Stack.Screen name="asset/[instrument]" options={{ title: 'Actif' }} />
        <Stack.Screen name="signal/[id]" options={{ title: 'Opportunité' }} />
        <Stack.Screen name="risk" options={{ title: 'Calculateur de risque' }} />
        <Stack.Screen name="paper" options={{ title: 'Paper trading (simulation)' }} />
        <Stack.Screen name="settings" options={{ title: 'Sécurité & réglages' }} />
      </Stack>
      {/* the lock screen covers everything, the content underneath is never visible while locked */}
      {state === 'locked' ? <LockScreen /> : null}
    </>
  );
}

export default function RootLayout() {
  return (
    <AuthProvider>
      <StatusBar style="light" />
      <Gate />
    </AuthProvider>
  );
}
