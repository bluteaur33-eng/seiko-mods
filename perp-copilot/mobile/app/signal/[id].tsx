import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { api } from '@/api/client';
import { usePoll } from '@/hooks/useApi';
import { Badge, Bullets, Button, Card, ErrorBox, KV, Loading, Row, SectionTitle, StatusBadge, T } from '@/components/ui';
import { colors } from '@/theme';
import { fmtPrice, label, timeAgo } from '@/lib/format';
import type { SignalRow } from '@/api/types';

export default function SignalSheet() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data: s, error, reload } = usePoll<SignalRow>(`/api/signals/${id}`, 20_000);
  const [msg, setMsg] = useState<string | null>(null);
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!s) return <Loading />;
  const d = s.detail;
  const col = s.direction === 'LONG' ? colors.long : colors.short;

  const simulate = async () => {
    try {
      await api('/api/paper/manual/from-signal', { method: 'POST', body: JSON.stringify({ signal_id: s.id }) });
      setMsg('Ajouté au paper trading (simulation, aucun ordre réel).');
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <Card style={{ borderLeftWidth: 3, borderLeftColor: col }}>
        <T muted size={11}>ACTIF</T>
        <T style={{ fontWeight: '800' }} size={18}>
          {s.instrument.replace('-PERP', '').replace('-', ' / ')} PERPETUAL
        </T>
        <Row style={{ marginTop: 6 }}>
          <Text style={{ color: col, fontWeight: '900', fontSize: 20, marginRight: 8 }}>{s.direction}</Text>
          <StatusBadge status={s.status} />
          <Badge text={s.timeframe} />
          <Badge text={label(s.strategy)} />
        </Row>
        <KV k="Zone d'entrée" v={`${fmtPrice(s.entry_low)} – ${fmtPrice(s.entry_high)}`} />
        <KV k="Stop loss indicatif" v={fmtPrice(s.stop_loss)} color={colors.short} />
        {s.take_profits.map((tp, i) => (
          <KV key={i} k={`Take profit ${i + 1}`} v={`${fmtPrice(tp)}  (R/R ${s.risk_reward[i]?.toFixed(2)})${d.tp_basis?.[i] ? ' · ' + d.tp_basis[i] : ''}`} color={colors.long} />
        ))}
        <KV k="Score du setup" v={`${s.score.toFixed(0)}/100`} color={colors.accent} />
        <T muted size={11}>
          score directionnel {d.score_detail.direction_score} · qualité stratégie {d.score_detail.strategy_quality} · {d.score_detail.regime_fit_why}
        </T>
        <KV k="Prix à la détection" v={`${fmtPrice(d.price_at_detection)} (${s.venue} perp)`} />
        <KV k="Déclencheur" v={d.trigger} />
        <T muted size={11}>Créé il y a {timeAgo(s.created_at)} · mis à jour il y a {timeAgo(s.updated_at)} {s.active ? '' : `· CLOS (${s.closed_reason})`}</T>
      </Card>

      <SectionTitle>Justification</SectionTitle>
      <Card>
        <Bullets items={d.justification} color={colors.text} />
      </Card>
      <SectionTitle>Éléments contradictoires</SectionTitle>
      <Card>
        <Bullets items={d.contradictions} color={colors.warn} />
      </Card>
      <SectionTitle>Invalidation</SectionTitle>
      <Card>
        <Bullets items={d.invalidation} color={colors.short} />
      </Card>

      <Button
        title="Préparer la position (calculateur)"
        onPress={() =>
          router.push({
            pathname: '/risk',
            params: { direction: s.direction.toLowerCase(), entry: String((s.entry_low + s.entry_high) / 2), stop: String(s.stop_loss), tps: s.take_profits.join(',') },
          })
        }
      />
      <Button title="Suivre en paper trading" color={colors.cardAlt} onPress={simulate} />
      {msg ? <T muted>{msg}</T> : null}
      <View style={{ marginVertical: 12 }}>
        <T muted size={11} style={{ textAlign: 'center' }}>
          {d.disclaimer} Vous exécutez vous-même, sur votre exchange, uniquement si vous le décidez.
        </T>
      </View>
    </ScrollView>
  );
}
