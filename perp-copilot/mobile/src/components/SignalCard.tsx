import { Text, View } from 'react-native';
import { router } from 'expo-router';
import { Badge, Card, KV, Row, StatusBadge, T } from './ui';
import { colors } from '@/theme';
import { fmtPrice, label, timeAgo } from '@/lib/format';
import type { SignalRow } from '@/api/types';

export function SignalCard({ s }: { s: SignalRow }) {
  const col = s.direction === 'LONG' ? colors.long : colors.short;
  return (
    <Card onPress={() => router.push(`/signal/${s.id}`)} style={{ borderLeftWidth: 3, borderLeftColor: col }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
        <T style={{ fontWeight: '700' }}>{s.instrument.replace(/-PERP$/, '').replace('-', ' / ')} PERP</T>
        <Text style={{ color: col, fontWeight: '800', fontSize: 16 }}>{s.direction}</Text>
      </View>
      <Row style={{ marginTop: 6 }}>
        <StatusBadge status={s.status} />
        <Badge text={s.timeframe} />
        <Badge text={label(s.strategy)} />
        <Badge text={`${s.score.toFixed(0)}/100`} color={colors.accent} />
      </Row>
      <KV k="Zone d'entrée" v={`${fmtPrice(s.entry_low)} – ${fmtPrice(s.entry_high)}`} />
      <KV k="Stop indicatif" v={fmtPrice(s.stop_loss)} color={colors.short} />
      <KV k="TP1 / TP2 / TP3" v={s.take_profits.map(fmtPrice).join('  ')} color={colors.long} />
      <KV k="R/R" v={s.risk_reward.map((x) => x.toFixed(1)).join(' / ')} />
      <T muted size={11}>
        {s.venue} perp · mis à jour il y a {timeAgo(s.updated_at)}
        {!s.active && s.closed_reason ? ` · clos: ${s.closed_reason}` : ''}
      </T>
    </Card>
  );
}
