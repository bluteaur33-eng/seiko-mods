import { useState } from 'react';
import { RefreshControl, ScrollView } from 'react-native';
import { router } from 'expo-router';
import { usePoll, useLive } from '@/hooks/useApi';
import { Badge, Bullets, Button, Card, ErrorBox, Loading, Row, Segmented, T } from '@/components/ui';
import { SignalCard } from '@/components/SignalCard';
import { colors } from '@/theme';
import type { DashboardItem, SignalRow } from '@/api/types';

export default function Signals() {
  const [mode, setMode] = useState<'active' | 'history'>('active');
  const { data, error, loading, reload } = usePoll<SignalRow[]>(`/api/signals?active=${mode === 'active'}&limit=100`, 15_000);
  const dash = usePoll<{ items: DashboardItem[] }>('/api/dashboard', 30_000);
  useLive((m) => (m.type === 'analysis' || m.type === 'alert') && reload());

  const rows = mode === 'history' ? (data ?? []).filter((s) => !s.active) : data ?? [];
  const order = { CONFIRMED: 0, SETUP: 1, WATCH: 2 } as Record<string, number>;
  rows.sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9) || b.score - a.score);

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={colors.muted} />}>
      <Segmented options={[{ v: 'active', l: 'Actives' }, { v: 'history', l: 'Historique' }]} value={mode} onChange={setMode} />
      <Row>
        <Button title="Calculateur de risque" onPress={() => router.push('/risk')} />
        <T> </T>
        <Button title="Paper trading" color={colors.cardAlt} onPress={() => router.push('/paper')} />
      </Row>
      {error ? <ErrorBox message={error} onRetry={reload} /> : null}
      {loading && !data ? <Loading /> : null}
      {rows.map((s) => (
        <SignalCard key={s.id} s={s} />
      ))}
      {mode === 'active' && data && rows.length === 0 ? (
        <>
          <T muted style={{ marginBottom: 8 }}>
            Aucune opportunité active. Le système n'invente pas de setup quand rien n'est intéressant.
          </T>
          {(dash.data?.items ?? []).map((it) =>
            it.analysis?.no_trade ? (
              <Card key={it.instrument}>
                <Row>
                  <Badge text="NO TRADE" color={colors.neutral} />
                  <T style={{ fontWeight: '700' }}>{it.instrument}</T>
                </Row>
                <Bullets items={it.analysis.no_trade.why.slice(0, 4)} />
                <T muted size={12}>{it.analysis.no_trade.advice}</T>
              </Card>
            ) : null,
          )}
        </>
      ) : null}
      <T muted size={10} style={{ textAlign: 'center', marginVertical: 12 }}>
        WATCH = en formation · SETUP = plusieurs éléments favorables · CONFIRMED = déclencheur identifié (jamais une garantie).
      </T>
    </ScrollView>
  );
}
