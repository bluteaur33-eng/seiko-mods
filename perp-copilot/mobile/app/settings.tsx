import { useState } from 'react';
import { Alert as RNAlert, ScrollView } from 'react-native';
import { api } from '@/api/client';
import { useAuth } from '@/auth/AuthContext';
import { usePoll } from '@/hooks/useApi';
import { registerForPush } from '@/lib/push';
import { Badge, Button, Card, KV, SectionTitle, T } from '@/components/ui';
import { colors } from '@/theme';
import { timeAgo } from '@/lib/format';

export default function Settings() {
  const { signOut, lock, biometricAvailable } = useAuth();
  const sessions = usePoll<any[]>('/api/auth/sessions', 60_000);
  const health = usePoll<Record<string, any>>('/api/health/data', 30_000);
  const [pushMsg, setPushMsg] = useState<string | null>(null);

  const revoke = (id: string) =>
    RNAlert.alert('Révoquer cette session ?', "L'appareil devra se reconnecter.", [
      { text: 'Annuler', style: 'cancel' },
      { text: 'Révoquer', style: 'destructive', onPress: () => api(`/api/auth/sessions/${id}`, { method: 'DELETE' }).then(sessions.reload) },
    ]);

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <SectionTitle>Sécurité</SectionTitle>
      <Card>
        <KV k="Biométrie" v={biometricAvailable ? 'Face ID / Touch ID actif' : 'indisponible (mot de passe)'} />
        <KV k="Verrouillage auto" v="5 min d'inactivité · 30 s en arrière-plan" />
        <Button title="Verrouiller maintenant" color={colors.cardAlt} onPress={lock} />
      </Card>

      <SectionTitle>Sessions actives</SectionTitle>
      {(sessions.data ?? []).map((s) => (
        <Card key={s.id}>
          <KV k={s.device_name + (s.current ? ' (cet appareil)' : '')} v={`IP ${s.ip ?? '—'}`} />
          <T muted size={11}>Créée il y a {timeAgo(s.created_at)} · utilisée il y a {timeAgo(s.last_used_at)}</T>
          {!s.current ? <T style={{ color: colors.short, marginTop: 4 }} onPress={() => revoke(s.id)}>Révoquer</T> : null}
        </Card>
      ))}
      <Button title="Révoquer toutes les autres sessions" color={colors.short} onPress={() => api('/api/auth/sessions/revoke-others', { method: 'POST' }).then(sessions.reload)} />

      <SectionTitle>Notifications</SectionTitle>
      <Card>
        <T muted size={12}>Les notifications sont discrètes: l'écran verrouillé n'affiche ni actif, ni prix, ni direction.</T>
        <Button title="Activer les notifications sur ce téléphone" onPress={() => registerForPush().then(setPushMsg).catch((e) => setPushMsg(e.message))} />
        {pushMsg ? <T muted>{pushMsg}</T> : null}
      </Card>

      <SectionTitle>État des sources de données</SectionTitle>
      <Card>
        {Object.entries(health.data ?? {}).map(([k, h]) =>
          k === 'news_feed_errors' ? (
            (h as string[] | null)?.length ? <T key={k} size={11} style={{ color: colors.warn }}>Flux news en erreur: {(h as string[]).join(' | ')}</T> : null
          ) : (
            <KV key={k} k={k} v={h ? `${h.ok ? 'OK' : 'ERREUR'} · ${timeAgo(h.last_run)}${h.ok ? '' : ` · ${h.last_error ?? ''}`}` : 'jamais exécuté'} color={h?.ok ? colors.long : colors.short} />
          ),
        )}
      </Card>

      <Badge text="Aucune exécution d'ordre — application d'analyse uniquement" color={colors.accent} />
      <Button title="Se déconnecter" color={colors.cardAlt} onPress={signOut} />
    </ScrollView>
  );
}
