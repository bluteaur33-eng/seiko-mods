import React from 'react';
import { Pressable } from 'react-native';
import { Tabs, router } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { colors } from '@/theme';

type IconName = React.ComponentProps<typeof Ionicons>['name'];
const icon = (name: IconName) => ({ color, size }: { color: unknown; size: number }) => <Ionicons name={name} color={color as string} size={size} />;

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: colors.bg },
        headerTintColor: colors.text,
        tabBarStyle: { backgroundColor: colors.bg, borderTopColor: colors.border },
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.faint,
        sceneStyle: { backgroundColor: colors.bg },
        headerRight: () => (
          <Pressable onPress={() => router.push('/settings')} style={{ paddingHorizontal: 16 }} hitSlop={10}>
            <Ionicons name="shield-checkmark-outline" size={20} color={colors.muted} />
          </Pressable>
        ),
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Dashboard', tabBarIcon: icon('speedometer-outline') }} />
      <Tabs.Screen name="signals" options={{ title: 'Signals', tabBarIcon: icon('flash-outline') }} />
      <Tabs.Screen name="orderflow" options={{ title: 'Order Flow', tabBarIcon: icon('pulse-outline') }} />
      <Tabs.Screen name="news" options={{ title: 'News & On-chain', tabBarIcon: icon('newspaper-outline') }} />
      <Tabs.Screen name="alerts" options={{ title: 'Alerts', tabBarIcon: icon('notifications-outline') }} />
    </Tabs>
  );
}
