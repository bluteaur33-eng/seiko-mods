import * as Notifications from 'expo-notifications';
import * as Device from 'expo-device';
import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { api } from '@/api/client';

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
  }),
});

/** Ask permission, get the Expo push token, register it with the backend. Returns a status message. */
export async function registerForPush(): Promise<string> {
  if (!Device.isDevice) return 'Les notifications nécessitent un vrai téléphone.';
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('alerts', {
      name: 'Alertes',
      importance: Notifications.AndroidImportance.HIGH,
      lockscreenVisibility: Notifications.AndroidNotificationVisibility.PRIVATE,
    });
  }
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== 'granted') status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== 'granted') return 'Permission refusée.';
  const projectId = Constants.expoConfig?.extra?.eas?.projectId || Constants.easConfig?.projectId;
  if (!projectId) return 'projectId EAS manquant (voir README: eas init).';
  const token = (await Notifications.getExpoPushTokenAsync({ projectId })).data;
  await api('/api/auth/push-device', { method: 'POST', body: JSON.stringify({ expo_token: token }) });
  return 'Notifications activées.';
}
