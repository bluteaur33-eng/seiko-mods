import { useState } from 'react';
import { RefreshControl, ScrollView, View } from 'react-native';
import { router } from 'expo-router';
import { api } from '@/api/client';
import { usePoll, useLive } from '@/hooks/useApi';
import { Badge, Button, Card, ErrorBox, Loading, Row, Segmented, T } from '@/components/ui';
import { colors } from '@/theme';
import { timeAgo } from '@/lib/format';
import type { AlertRow } from '@/api/types';

const prioColor = { high: colors.short, medium: colors.warn, low: colors.neutral };

export default function Alerts() {
  const [prio, setPrio] = useState<'all' | 'high' | 'medium'>('all');
  const { data, error, loading, reload } = usePoll<AlertRow[]>('/api/alerts?limit=200', 20_000);
  useLive((m) => m.type === 'alert' && reload());
  const rows = (data ?? []).filter((a) => prio === 'all' || a.priority === prio);

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={colors.muted} />}>
      <Segmented options={[{ v: 'all', l: 'Toutes' }, { v: 'high', l: 'Haute' }, { v: 'medium', l: 'Moyenne' }]} value={prio} onChange={setPrio} />
      <Button title="Tout marquer comme lu" color={colors.cardAlt} onPress={() => api('/api/alerts/read-all', { method: 'POST' }).then(reload)} />
      {error ? <ErrorBox message={error} onRetry={reload} /> : null}
      {loading && !data ? <Loading /> : null}
      {rows.map((a) => (
        <Card
          key={a.id}
          style={{ borderLeftWidth: 3, borderLeftColor: prioColor[a.priority], opacity: a.read ? 0.7 : 1 }}
          onPress={a.data?.signal_id ? () => router.push(`/signal/${a.data.signal_id}`) : a.instrument ? () => router.push(`/asset/${a.instrument}`) : undefined}
        >
          <Row>
            <Badge text={a.priority.toUpperCase()} color={prioColor[a.priority]} />
            <Badge text={a.kind} />
            <T muted size={11}>il y a {timeAgo(a.created_at)}</T>
          </Row>
          <T style={{ fontWeight: '700' }}>{a.title}</T>
          <T size={13}>{a.body}</T>
          <View style={{ marginTop: 4 }}>
            <T muted size={12}>Pourquoi: {a.reason}</T>
          </View>
        </Card>
      ))}
      {data && !rows.length ? <T muted>Aucune alerte.</T> : null}
    </ScrollView>
  );
}
