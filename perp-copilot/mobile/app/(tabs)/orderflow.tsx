import { useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { usePoll } from '@/hooks/useApi';
import { Badge, Bullets, Card, ErrorBox, KV, Loading, Row, SectionTitle, Segmented, Stat, T } from '@/components/ui';
import { HBars, LineChart } from '@/components/charts';
import { colors } from '@/theme';
import { fmtCompact, fmtFunding, fmtPct, fmtPrice, timeAgo } from '@/lib/format';

type Win = { buy_volume: number; sell_volume: number; delta: number; trades: number };

export default function OrderFlow() {
  const inst = usePoll<string[]>('/api/instruments', 300_000);
  const [sel, setSel] = useState('SOL-USDT-PERP');
  const { data, error, loading, reload } = usePoll<any>(`/api/market/${sel}/orderflow`, 5_000);
  const opts = (inst.data ?? ['SOL-USDT-PERP']).map((v) => ({ v, l: v.replace('-PERP', '').replace('-', '/') }));

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={colors.muted} />}>
      <Segmented options={opts} value={sel} onChange={setSel} />
      {error ? <ErrorBox message={error} onRetry={reload} /> : null}
      {loading && !data ? <Loading /> : data ? <Body d={data} /> : null}
    </ScrollView>
  );
}

function Body({ d }: { d: any }) {
  const ob = d.orderbook;
  const fl = d.flow;
  const dv = d.derivatives;
  return (
    <>
      <SectionTitle>Carnet d'ordres</SectionTitle>
      {ob?.available ? (
        <Card>
          <T muted size={11}>{ob.venue} perp · {timeAgo(ob.ts)}</T>
          <Row>
            <Stat label="Spread" value={`${ob.spread_bps} bps`} />
            <Stat label="Mid" value={fmtPrice(ob.mid)} />
          </Row>
          {Object.entries(ob.depth).map(([k, v]: [string, any]) => (
            <View key={k} style={{ marginVertical: 3 }}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                <T muted size={12}>Profondeur ±{k}</T>
                <T size={12} style={{ color: v.imbalance >= 0 ? colors.long : colors.short }}>déséquilibre {v.imbalance >= 0 ? '+' : ''}{(v.imbalance * 100).toFixed(1)}%</T>
              </View>
              <View style={{ flexDirection: 'row', height: 8, borderRadius: 4, overflow: 'hidden', marginTop: 2 }}>
                <View style={{ flex: v.bid || 0.0001, backgroundColor: colors.long }} />
                <View style={{ flex: v.ask || 0.0001, backgroundColor: colors.short }} />
              </View>
              <T muted size={10}>bids {fmtCompact(v.bid_usd)} $ · asks {fmtCompact(v.ask_usd)} $</T>
            </View>
          ))}
          <T muted size={12} style={{ marginTop: 6 }}>Murs (≥ 5× la taille médiane, ±2%)</T>
          {ob.walls.length ? (
            ob.walls.slice(0, 6).map((w: any, i: number) => (
              <KV key={i} k={`${w.side === 'bid' ? 'Achat' : 'Vente'} @ ${fmtPrice(w.price)} (${fmtPct(w.dist_pct)})`} v={`${fmtCompact(w.size)} · ×${w.x_median}`} color={w.side === 'bid' ? colors.long : colors.short} />
            ))
          ) : (
            <T muted size={12}>Aucun mur significatif.</T>
          )}
          {ob.walls_dynamics ? (
            <>
              <KV k="Liquidité retirée (10 min)" v={`bids ${ob.walls_dynamics.pulled_count?.bid ?? 0} · asks ${ob.walls_dynamics.pulled_count?.ask ?? 0}`} />
              {ob.walls_dynamics.spoofing_suspicion?.bid || ob.walls_dynamics.spoofing_suspicion?.ask ? (
                <Badge text="Suspicion de spoofing (indice, pas une preuve)" color={colors.warn} />
              ) : null}
            </>
          ) : null}
        </Card>
      ) : (
        <T muted>Carnet indisponible.</T>
      )}

      <SectionTitle>Flux agressif (trades)</SectionTitle>
      {fl ? (
        <Card>
          <T muted size={11}>{fl.source}</T>
          {(['1m', '5m', '15m', '1h'] as const).map((k) => {
            const w: Win = fl[k];
            const tot = w.buy_volume + w.sell_volume || 1;
            return (
              <View key={k} style={{ marginVertical: 3 }}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                  <T size={12}>{k}</T>
                  <T size={12} mono style={{ color: w.delta >= 0 ? colors.long : colors.short }}>Δ {fmtCompact(w.delta)}</T>
                </View>
                <View style={{ flexDirection: 'row', height: 6, borderRadius: 3, overflow: 'hidden' }}>
                  <View style={{ width: `${(w.buy_volume / tot) * 100}%`, backgroundColor: colors.long }} />
                  <View style={{ flex: 1, backgroundColor: colors.short }} />
                </View>
              </View>
            );
          })}
          {fl.absorption ? <Badge text={fl.absorption.detail} color={colors.warn} /> : null}
          <LineChart title="CVD live (flux trades)" values={(fl.cvd_series ?? []).map((p: any) => p.cvd)} color={colors.accent} format={fmtCompact} />
          {fl.large_trades?.length ? (
            <>
              <T muted size={12}>Gros ordres agressifs (≥ {fmtCompact(fl.large_trade_threshold)})</T>
              {fl.large_trades.slice(-6).reverse().map((t: any, i: number) => (
                <KV key={i} k={`${t.side === 'buy' ? 'Achat' : 'Vente'} @ ${fmtPrice(t.price)}`} v={`${fmtCompact(t.qty)} · ${timeAgo(t.ts)}`} color={t.side === 'buy' ? colors.long : colors.short} />
              ))}
            </>
          ) : null}
        </Card>
      ) : (
        <T muted>Flux de trades indisponible (stream non connecté).</T>
      )}

      <SectionTitle>CVD par timeframe (bougies)</SectionTitle>
      <Card>
        {Object.entries(d.candle_delta ?? {}).map(([tf, v]: [string, any]) =>
          v?.available ? (
            <View key={tf}>
              <LineChart title={`CVD ${tf} · Δ20 ${fmtCompact(v.delta_20)}${v.cvd_divergence ? ` · divergence ${v.cvd_divergence}` : ''}`} values={v.cvd_series ?? []} color={(v.delta_20 ?? 0) >= 0 ? colors.long : colors.short} height={60} format={fmtCompact} />
            </View>
          ) : null,
        )}
        <T muted size={10}>Source: volume acheteur agressif des klines {Object.values(d.candle_delta ?? {}).find((x: any) => x?.source) ? '(' + (Object.values(d.candle_delta).find((x: any) => x?.source) as any).source + ')' : ''}</T>
      </Card>

      <SectionTitle>Open Interest</SectionTitle>
      {dv?.oi?.available ? (
        <Card>
          <T muted size={11}>{dv.oi_source}</T>
          <Row>
            <Stat label="OI" value={fmtCompact(dv.oi.current)} />
            <Stat label="1h" value={fmtPct(dv.oi.change_1h_pct)} />
            <Stat label="4h" value={fmtPct(dv.oi.change_4h_pct)} />
            <Stat label="24h" value={fmtPct(dv.oi.change_24h_pct)} />
          </Row>
          <LineChart title="OI (5 min)" values={dv.oi.series.map((p: any) => p.oi)} format={fmtCompact} />
          {dv.oi.quadrant ? (
            <>
              <Badge text={dv.oi.quadrant.label} color={colors.accent} />
              <T muted size={12}>Lectures possibles (aucune conclusion automatique):</T>
              <Bullets items={dv.oi.quadrant.readings} />
            </>
          ) : null}
          {dv.open_interest_by_venue ? (
            <T muted size={11}>
              Par plateforme: {Object.entries(dv.open_interest_by_venue).map(([v, x]: any) => `${v} ${fmtCompact(x)}`).join(' · ')} (non additionnés)
            </T>
          ) : null}
        </Card>
      ) : (
        <T muted>Historique d'OI indisponible.</T>
      )}

      <SectionTitle>Funding</SectionTitle>
      {dv?.funding ? (
        <Card>
          {Object.entries(dv.funding.by_venue ?? {}).map(([v, f]: [string, any]) => (
            <KV key={v} k={`${v} (/${f.interval_h}h)`} v={`${fmtFunding(f.rate)} · ≈${f.rate_8h_equiv_pct}%/8h · ${f.annualized_pct}%/an`} color={f.rate >= 0 ? colors.long : colors.short} />
          ))}
          {dv.funding.cross_venue_spread_8h_pct !== undefined ? <KV k="Écart entre plateformes (8h)" v={`${dv.funding.cross_venue_spread_8h_pct}%`} /> : null}
          {dv.funding.zscore !== undefined ? <KV k="Z-score vs historique" v={String(dv.funding.zscore)} /> : null}
          <Badge text={dv.funding.crowding ?? 'neutre'} color={dv.funding.crowding ? colors.warn : colors.neutral} />
          <T muted size={12}>{dv.funding.crowding_note}</T>
          {dv.funding.history?.length ? <LineChart title={`Historique funding (${dv.funding.history_source})`} values={dv.funding.history.map((p: any) => p.rate * 100)} format={(x) => `${x.toFixed(4)}%`} height={60} /> : null}
          {dv.long_short_accounts?.length ? (
            <KV k="Ratio long/short (comptes, Binance)" v={dv.long_short_accounts[dv.long_short_accounts.length - 1].ratio.toFixed(2)} />
          ) : null}
        </Card>
      ) : null}

      <SectionTitle>Liquidations</SectionTitle>
      {fl?.liquidations ? (
        <Card>
          {(['5m', '1h', '24h'] as const).map((k) => (
            <KV key={k} k={k} v={`longs ${fmtCompact(fl.liquidations[k].long_usd)} $ · shorts ${fmtCompact(fl.liquidations[k].short_usd)} $`} />
          ))}
          {fl.liquidations.observed_clusters_4h?.length ? (
            <>
              <T muted size={12}>Clusters de liquidations OBSERVÉES (4h)</T>
              {fl.liquidations.observed_clusters_4h.slice(0, 5).map((c: any, i: number) => (
                <KV key={i} k={fmtPrice(c.price)} v={`L ${fmtCompact(c.long_usd)} · S ${fmtCompact(c.short_usd)}`} />
              ))}
            </>
          ) : null}
          <T muted size={10}>{fl.liquidations.note}</T>
        </Card>
      ) : (
        <T muted>Flux de liquidations indisponible.</T>
      )}

      <SectionTitle>Zones de liquidité</SectionTitle>
      <Card>
        {Object.entries(d.liquidity_pools ?? {}).map(([tf, pools]: [string, any]) =>
          pools?.length ? (
            <View key={tf}>
              <T muted size={12}>{tf}</T>
              {pools.slice(0, 4).map((p: any, i: number) => (
                <KV key={i} k={`${p.side}`} v={`${fmtPrice(p.price)} (${p.touches} touches)`} />
              ))}
            </View>
          ) : null,
        )}
        <Text style={{ color: colors.warn, fontSize: 11, marginTop: 4 }}>
          ESTIMATION structurelle (plus hauts/bas égaux), pas une donnée d'ordres réelle. {d.heatmap?.reason}
        </Text>
      </Card>

      <SectionTitle>Volume Profile</SectionTitle>
      <Card>
        {Object.entries(d.volume_profile ?? {}).map(([tf, vp]: [string, any]) =>
          vp?.poc ? <KV key={tf} k={tf} v={`POC ${fmtPrice(vp.poc)} · VAH ${fmtPrice(vp.vah)} · VAL ${fmtPrice(vp.val)}`} /> : null,
        )}
        {ob?.levels ? (
          <>
            <T muted size={12} style={{ marginTop: 6 }}>Profondeur du carnet (40 niveaux)</T>
            <HBars rows={[...ob.levels.asks].reverse().map((l: number[]) => ({ price: l[0], a: 0, b: l[1] })).concat(ob.levels.bids.map((l: number[]) => ({ price: l[0], a: l[1] })))} height={200} />
          </>
        ) : null}
      </Card>
    </>
  );
}
