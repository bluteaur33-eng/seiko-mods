import { useState } from 'react';
import { RefreshControl, ScrollView } from 'react-native';
import { api } from '@/api/client';
import { usePoll } from '@/hooks/useApi';
import { Badge, Card, ErrorBox, KV, Row, SectionTitle, Segmented, Stat, T } from '@/components/ui';
import { colors } from '@/theme';
import { fmtPrice, label, timeAgo } from '@/lib/format';

export default function Paper() {
  const [src, setSrc] = useState<'auto' | 'manual'>('auto');
  const stats = usePoll<any>(`/api/paper/${src}/stats`, 20_000);
  const trades = usePoll<any[]>(`/api/paper/${src}/trades`, 20_000);
  const s = stats.data;
  const reload = () => {
    stats.reload();
    trades.reload();
  };

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={colors.muted} />}>
      <Segmented options={[{ v: 'auto', l: 'Suivi auto des signaux' }, { v: 'manual', l: 'Mes simulations' }]} value={src} onChange={setSrc} />
      <Badge text="SIMULATION — résultats non réels" color={colors.warn} />
      {stats.error ? <ErrorBox message={stats.error} onRetry={reload} /> : null}
      {s ? (
        <Card>
          <Row>
            <Stat label="Équité virtuelle" value={`${s.equity} $`} sub={`capital ${s.initial_capital} $`} />
            <Stat label="PnL net" value={`${s.net_pnl} $`} color={s.net_pnl >= 0 ? colors.long : colors.short} />
          </Row>
          <Row>
            <Stat label="Win rate" value={s.win_rate === null ? '—' : `${s.win_rate}%`} />
            <Stat label="Profit factor" value={s.profit_factor === null ? '—' : String(s.profit_factor)} />
            <Stat label="Drawdown max" value={`${s.max_drawdown} $`} />
          </Row>
          <T muted size={11}>
            {s.trades_closed} clôturés · {s.trades_open} ouverts · {s.trades_pending} en attente · risque {s.risk_per_trade_pct}%/trade
          </T>
          {src === 'auto' ? (
            <T muted size={11}>Chaque signal SETUP/CONFIRMED est suivi automatiquement (entrée au milieu de la zone) pour mesurer la qualité des signaux.</T>
          ) : null}
        </Card>
      ) : null}
      {s && Object.keys(s.by_strategy).length ? (
        <>
          <SectionTitle>Par stratégie</SectionTitle>
          <Card>
            {Object.entries(s.by_strategy).map(([k, x]: any) => (
              <KV key={k} k={label(k)} v={`${x.trades} trades · ${x.win_rate}% · ${x.net_pnl} $`} />
            ))}
          </Card>
          <SectionTitle>Par timeframe</SectionTitle>
          <Card>
            {Object.entries(s.by_timeframe).map(([k, x]: any) => (
              <KV key={k} k={k} v={`${x.trades} trades · ${x.win_rate}% · ${x.net_pnl} $`} />
            ))}
          </Card>
        </>
      ) : null}
      <SectionTitle>Positions simulées</SectionTitle>
      {(trades.data ?? []).map((t) => (
        <Card key={t.id}>
          <Row>
            <T style={{ fontWeight: '700', color: t.direction === 'long' ? colors.long : colors.short, marginRight: 6 }}>{t.direction.toUpperCase()}</T>
            <T style={{ marginRight: 6 }}>{t.instrument}</T>
            <Badge text={t.status} />
            {t.exit_reason ? <Badge text={t.exit_reason} /> : null}
          </Row>
          <KV k="Entrée / SL" v={`${fmtPrice(t.entry_price)} / ${fmtPrice(t.stop_loss)}`} />
          <KV k="TPs" v={t.take_profits.map((x: number, i: number) => `${fmtPrice(x)}${t.tp_hit[i] ? ' ✓' : ''}`).join('  ')} />
          <KV k="PnL réalisé (frais inclus)" v={`${t.realized_pnl.toFixed(2)} $`} color={t.realized_pnl >= 0 ? colors.long : colors.short} />
          <T muted size={11}>{t.strategy} · {t.timeframe} · créé il y a {timeAgo(t.created_at)}</T>
          {src === 'manual' && t.status === 'pending' ? (
            <T style={{ color: colors.accent, marginTop: 4 }} onPress={() => api(`/api/paper/manual/trades/${t.id}/cancel`, { method: 'POST' }).then(reload)}>
              Annuler
            </T>
          ) : null}
        </Card>
      ))}
      {trades.data && !trades.data.length ? <T muted>Aucune position simulée.</T> : null}
    </ScrollView>
  );
}
