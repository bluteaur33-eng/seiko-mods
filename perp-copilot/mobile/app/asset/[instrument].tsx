import { useMemo, useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { Stack, useLocalSearchParams } from 'expo-router';
import { usePoll } from '@/hooks/useApi';
import { Badge, Bullets, Card, ErrorBox, KV, Loading, Row, ScoreBar, SectionTitle, Segmented, StatusBadge, T, TrendBadge } from '@/components/ui';
import { CandleChart, Level, Zone } from '@/components/charts';
import { colors, trendColor } from '@/theme';
import { fmtCompact, fmtFunding, fmtPct, fmtPrice, label, timeAgo } from '@/lib/format';
import type { Ticker } from '@/api/types';

const TFS = ['1m', '5m', '15m', '1h', '4h', '1d'] as const;
type TF = (typeof TFS)[number];

export default function Asset() {
  const { instrument } = useLocalSearchParams<{ instrument: string }>();
  const { data: a, error, loading, reload } = usePoll<any>(`/api/market/${instrument}/analysis`, 20_000);
  const tick = usePoll<Record<string, Ticker | { error: string } | null>>(`/api/market/${instrument}/tickers`, 10_000);
  const [tf, setTf] = useState<TF>('15m');
  const [showSignal, setShowSignal] = useState(0);

  const t = a?.timeframes?.[tf];
  const sig = a?.signals?.[showSignal];
  const { levels, zones } = useMemo(() => {
    const lv: Level[] = [];
    const zn: Zone[] = [];
    if (t?.available) {
      t.structure.supports.slice(0, 2).forEach((s: any) => lv.push({ price: s.price, color: colors.long, label: 'S', dashed: true }));
      t.structure.resistances.slice(0, 2).forEach((s: any) => lv.push({ price: s.price, color: colors.short, label: 'R', dashed: true }));
      if (t.indicators.vwap) lv.push({ price: t.indicators.vwap, color: colors.warn, label: 'VWAP', dashed: true });
      if (t.volume_profile?.poc) lv.push({ price: t.volume_profile.poc, color: colors.muted, label: 'POC', dashed: true });
    }
    if (sig) {
      zn.push({ low: sig.entry_low, high: sig.entry_high, color: sig.direction === 'LONG' ? colors.long : colors.short });
      lv.push({ price: sig.stop_loss, color: colors.short, label: 'SL' });
      sig.take_profits.forEach((p: number, i: number) => lv.push({ price: p, color: colors.long, label: `TP${i + 1}` }));
    }
    return { levels: lv, zones: zn };
  }, [t, sig]);

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={colors.muted} />}>
      <Stack.Screen options={{ title: String(instrument).replace('-PERP', ' PERP').replace('-', ' / ') }} />
      {error ? <ErrorBox message={error} onRetry={reload} /> : null}
      {loading && !a ? <Loading /> : null}

      <SectionTitle>Prix par plateforme (jamais additionnés)</SectionTitle>
      <Card>
        {Object.entries(tick.data ?? {}).map(([venue, x]) =>
          x && 'last' in x ? (
            <KV key={venue} k={`${venue} (${x.venue_kind.toUpperCase()}, perp)`} v={`${fmtPrice(x.last)} · ${fmtPct(x.change_24h_pct)} · F ${fmtFunding(x.funding_rate)} · OI ${fmtCompact(x.open_interest)}`} />
          ) : (
            <KV key={venue} k={venue} v={x && 'error' in x ? 'indisponible' : 'non listé'} color={colors.faint} />
          ),
        )}
      </Card>

      {a ? (
        <>
          <Card>
            <Row>
              <TrendBadge trend={a.multi_timeframe.trend} />
              <Badge text={label(a.multi_timeframe.alignment)} color={trendColor(a.multi_timeframe.trend)} />
              {a.regime?.available ? <Badge text={`${a.regime.label} · ${a.regime.character}`} color={colors.accent} /> : null}
              {a.regime?.tags?.map((x: string) => <Badge key={x} text={x} />)}
            </Row>
            <ScoreBar title="Score LONG" value={a.scores.long} color={colors.long} />
            <ScoreBar title="Score SHORT" value={a.scores.short} color={colors.short} />
            <T muted size={10}>
              Analyse {a.analysis_venue} perp · il y a {timeAgo(a.generated_at)} · {a.scores.disclaimer}
            </T>
          </Card>

          <Segmented options={TFS.map((v) => ({ v, l: v }))} value={tf} onChange={setTf} />
          <Card>
            {t?.available ? (
              <>
                <CandleChart data={t.chart} levels={levels} zones={zones} />
                <Row style={{ marginTop: 6 }}>
                  <TrendBadge trend={t.trend} />
                  {t.phases.map((p: string) => (
                    <Badge key={p} text={label(p)} />
                  ))}
                </Row>
              </>
            ) : (
              <T muted>{t?.reason ?? 'timeframe non disponible'}</T>
            )}
            {a.signals.length > 1 ? (
              <Segmented options={a.signals.map((s: any, i: number) => ({ v: String(i), l: `${s.direction} ${s.timeframe}` }))} value={String(showSignal)} onChange={(v) => setShowSignal(Number(v))} />
            ) : null}
          </Card>

          <SectionTitle>Tendance par unité de temps</SectionTitle>
          <Card>
            {TFS.map((k) => {
              const x = a.timeframes[k];
              if (!x) return null;
              return (
                <View key={k} style={{ flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 4 }}>
                  <T style={{ width: 40 }}>{k}</T>
                  {x.available ? (
                    <>
                      <Text style={{ color: trendColor(x.trend), flex: 1 }}>{label(x.trend)}</Text>
                      <T mono size={12} style={{ color: trendColor(x.trend) }}>{x.trend_score > 0 ? '+' : ''}{x.trend_score}</T>
                      <T muted size={11} style={{ width: 90, textAlign: 'right' }}>RSI {x.indicators.rsi?.toFixed(0)} · ADX {x.indicators.adx?.toFixed(0)}</T>
                    </>
                  ) : (
                    <T muted>indisponible</T>
                  )}
                </View>
              );
            })}
          </Card>

          {t?.available ? (
            <>
              <SectionTitle>Indicateurs {tf}</SectionTitle>
              <Card>
                <KV k="EMA 9 / 21 / 50 / 200" v={[t.indicators.ema9, t.indicators.ema21, t.indicators.ema50, t.indicators.ema200].map(fmtPrice).join(' / ')} />
                <KV k="VWAP" v={fmtPrice(t.indicators.vwap)} />
                <KV k="RSI / MACD hist" v={`${t.indicators.rsi?.toFixed(1)} / ${t.indicators.macd_hist?.toFixed(4)}`} />
                <KV k="ATR (%)" v={`${fmtPrice(t.indicators.atr)} (${t.indicators.atr_pct}%) · pct ${t.indicators.atr_percentile}`} />
                <KV k="Bollinger" v={`${fmtPrice(t.indicators.bb_lower)} – ${fmtPrice(t.indicators.bb_upper)}`} />
                <KV k="Volume relatif" v={`×${t.indicators.relative_volume ?? '—'}`} />
                <KV k="POC / VAH / VAL" v={[t.volume_profile?.poc, t.volume_profile?.vah, t.volume_profile?.val].map(fmtPrice).join(' / ')} />
                <KV k={`Fibonacci (${t.structure.fibonacci.leg})`} v={['0.382', '0.5', '0.618'].map((r) => `${r}: ${fmtPrice(t.structure.fibonacci.levels[r])}`).join('  ')} />
              </Card>
              <SectionTitle>Structure {tf}</SectionTitle>
              <Card>
                <KV k="Biais" v={t.structure.bias} />
                <KV k="Swings récents" v={t.structure.swings.filter((s: any) => s.label).slice(-6).map((s: any) => s.label).join(' ')} />
                {t.structure.last_events.map((e: any, i: number) => (
                  <KV key={i} k={`${e.kind} ${e.direction}`} v={fmtPrice(e.level)} color={e.direction === 'bullish' ? colors.long : colors.short} />
                ))}
                {t.structure.fvg.map((z: any, i: number) => (
                  <KV key={`f${i}`} k={`FVG ${z.direction}`} v={`${fmtPrice(z.bottom)} – ${fmtPrice(z.top)}`} />
                ))}
                {t.structure.order_blocks.map((z: any, i: number) => (
                  <KV key={`o${i}`} k={`Order block ${z.direction}`} v={`${fmtPrice(z.bottom)} – ${fmtPrice(z.top)}`} />
                ))}
                {t.structure.sweep ? <Badge text={`Sweep ${t.structure.sweep.direction} @ ${fmtPrice(t.structure.sweep.swept_level)}`} color={colors.warn} /> : null}
                <KV k="Supports" v={t.structure.supports.map((s: any) => fmtPrice(s.price)).join(' · ') || '—'} color={colors.long} />
                <KV k="Résistances" v={t.structure.resistances.map((s: any) => fmtPrice(s.price)).join(' · ') || '—'} color={colors.short} />
              </Card>
            </>
          ) : null}

          <SectionTitle>Composition des scores</SectionTitle>
          <Card>
            {Object.entries(a.scores.components).map(([k, c]: [string, any]) => (
              <View key={k} style={{ paddingVertical: 3 }}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
                  <T size={13}>{k} <T muted size={11}>(poids {c.weight})</T></T>
                  <T mono size={13} style={{ color: c.value === null ? colors.faint : c.value > 0 ? colors.long : c.value < 0 ? colors.short : colors.neutral }}>
                    {c.value === null ? 'n/d' : (c.value > 0 ? '+' : '') + c.value.toFixed(2)}
                  </T>
                </View>
                <T muted size={11}>{c.why}</T>
              </View>
            ))}
            <T muted size={11}>Qualité volatilité: {a.scores.volatility_quality.why}</T>
            {a.scores.missing_components.length ? <T size={11} style={{ color: colors.warn }}>Données manquantes (exclues du calcul): {a.scores.missing_components.join(', ')}</T> : null}
          </Card>

          {a.scenarios?.available ? (
            <>
              <SectionTitle>Scénarios ({a.scenarios.timeframe})</SectionTitle>
              {(['bullish', 'bearish', 'neutral'] as const).map((k) => {
                const sc = a.scenarios[k];
                const col = k === 'bullish' ? colors.long : k === 'bearish' ? colors.short : colors.neutral;
                return (
                  <Card key={k} style={{ borderLeftWidth: 3, borderLeftColor: col }}>
                    <T style={{ fontWeight: '700', color: col }}>{k === 'bullish' ? 'Haussier' : k === 'bearish' ? 'Baissier' : 'Neutre'}</T>
                    <KV k="Déclencheur" v={sc.trigger} />
                    <T muted size={12}>Confirmation attendue: {sc.confirmation}</T>
                    <KV k="Zone" v={sc.zone.map(fmtPrice).join(' – ')} />
                    <KV k="Objectifs" v={sc.targets.map(fmtPrice).join(' · ')} />
                    <KV k="Invalidation" v={sc.invalidation} />
                    <T muted size={12}>Éléments favorables:</T>
                    <Bullets items={sc.supporting} />
                    <T muted size={12}>Éléments contradictoires:</T>
                    <Bullets items={sc.contradicting} />
                  </Card>
                );
              })}
            </>
          ) : null}

          <SectionTitle>Opportunités</SectionTitle>
          {a.signals.length ? (
            a.signals.map((s: any, i: number) => (
              <Card key={i}>
                <Row>
                  <Text style={{ color: s.direction === 'LONG' ? colors.long : colors.short, fontWeight: '800', marginRight: 6 }}>{s.direction}</Text>
                  <StatusBadge status={s.status} />
                  <Badge text={s.timeframe} />
                  <Badge text={`${s.score}/100`} color={colors.accent} />
                </Row>
                <KV k="Zone" v={`${fmtPrice(s.entry_low)} – ${fmtPrice(s.entry_high)}`} />
                <KV k="SL / TPs" v={`${fmtPrice(s.stop_loss)} → ${s.take_profits.map(fmtPrice).join(' · ')}`} />
                <T muted size={11}>Voir l'onglet Signals pour la fiche complète.</T>
              </Card>
            ))
          ) : a.no_trade ? (
            <Card>
              <Badge text="NO TRADE" />
              <Bullets items={a.no_trade.why} />
              <T muted size={12}>{a.no_trade.advice}</T>
            </Card>
          ) : null}
        </>
      ) : null}
    </ScrollView>
  );
}
