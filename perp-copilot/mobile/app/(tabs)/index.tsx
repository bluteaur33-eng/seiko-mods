import { useState } from 'react';
import { RefreshControl, ScrollView, Text, View } from 'react-native';
import { router } from 'expo-router';
import { usePoll, useLive } from '@/hooks/useApi';
import { Badge, Bullets, Card, ErrorBox, Loading, Row, ScoreBar, SectionTitle, Stat, StatusBadge, T, TrendBadge } from '@/components/ui';
import { colors, trendColor } from '@/theme';
import { fmtCompact, fmtFunding, fmtPct, fmtPrice, label, timeAgo } from '@/lib/format';
import type { DashboardItem, NewsRow } from '@/api/types';

type Dash = { primary_venue: string; items: DashboardItem[]; server_time: number };

export default function Dashboard() {
  const { data, error, loading, reload } = usePoll<Dash>('/api/dashboard', 10_000);
  const news = usePoll<NewsRow[]>('/api/news?hours=12', 60_000);
  const [live, setLive] = useState<Record<string, number>>({});
  useLive((m) => {
    if (m.type === 'ticker') setLive((p) => ({ ...p, [m.instrument]: m.last }));
    if (m.type === 'analysis') reload();
  });

  if (loading && !data) return <Loading />;
  const items = data?.items ?? [];
  const sol = items.find((i) => i.instrument === 'SOL-USDT-PERP') ?? items[0];
  const others = items.filter((i) => i !== sol);

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} tintColor={colors.muted} />}>
      {error ? <ErrorBox message={error} onRetry={reload} /> : null}
      {sol ? <Hero item={sol} live={live[sol.instrument]} venue={data!.primary_venue} /> : null}

      <SectionTitle>Autres marchés</SectionTitle>
      {others.map((it) => (
        <Compact key={it.instrument} item={it} live={live[it.instrument]} />
      ))}

      <SectionTitle>Dernières actualités</SectionTitle>
      {(news.data ?? []).slice(0, 4).map((n) => (
        <Card key={n.id} onPress={() => router.push('/(tabs)/news')}>
          <Row>
            <Badge text={n.importance} color={n.importance === 'high' ? colors.warn : colors.neutral} />
            <Badge text={n.sentiment} color={n.sentiment === 'bullish' ? colors.long : n.sentiment === 'bearish' ? colors.short : colors.neutral} />
            {n.is_rumor ? <Badge text="RUMEUR" color={colors.warn} /> : null}
            <T muted size={11}>{n.source} · {timeAgo(n.published_at)}</T>
          </Row>
          <T size={13}>{n.title}</T>
        </Card>
      ))}
      {!news.data?.length ? <T muted>Aucune actualité récente.</T> : null}
      <T muted size={10} style={{ textAlign: 'center', marginVertical: 16 }}>
        Aide à la décision uniquement — aucun ordre n'est passé par l'application.
      </T>
    </ScrollView>
  );
}

function Hero({ item, live, venue }: { item: DashboardItem; live?: number; venue: string }) {
  const t = item.ticker;
  const a = item.analysis;
  const price = live ?? t?.last;
  const fundingPrimary = item.funding?.[venue] ?? (item.funding ? Object.values(item.funding)[0] : undefined);
  const liq = item.liquidations_1h;
  return (
    <Card onPress={() => router.push(`/asset/${item.instrument}`)}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <T style={{ fontWeight: '800' }} size={16}>SOL / USDT PERP</T>
        <T muted size={11}>{t ? `${t.venue} · ${t.venue_kind.toUpperCase()}` : 'source indisponible'}</T>
      </View>
      <View style={{ flexDirection: 'row', alignItems: 'baseline', marginTop: 4 }}>
        <Text style={{ color: colors.text, fontSize: 34, fontWeight: '800', fontVariant: ['tabular-nums'] }}>{fmtPrice(price)}</Text>
        <Text style={{ marginLeft: 10, fontSize: 16, fontWeight: '700', color: (t?.change_24h_pct ?? 0) >= 0 ? colors.long : colors.short }}>{fmtPct(t?.change_24h_pct)}</Text>
      </View>
      <Row style={{ marginTop: 6 }}>
        {a ? <TrendBadge trend={a.multi_timeframe.trend} /> : <Badge text="analyse en attente" />}
        {a ? <Badge text={label(a.multi_timeframe.alignment)} color={trendColor(a.multi_timeframe.trend)} /> : null}
        {a?.regime.available ? <Badge text={`Régime: ${a.regime.label}`} color={colors.accent} /> : null}
        {a?.regime.tags.map((x) => <Badge key={x} text={x} />)}
      </Row>
      <Row style={{ marginTop: 6 }}>
        <Stat label="Volume 24h" value={fmtCompact(t?.volume_24h_quote)} sub="USD, perp" />
        <Stat label="Open Interest" value={fmtCompact(item.open_interest)} sub={`1h ${fmtPct(item.oi_change_1h_pct)}`} />
        <Stat label="Funding" value={fmtFunding(fundingPrimary?.rate)} sub={fundingPrimary ? `/${fundingPrimary.interval_h}h` : ''} />
      </Row>
      <Row>
        <Stat label="Delta 15m" value={fmtCompact(item.cvd_15m_delta)} color={(item.cvd_15m_delta ?? 0) >= 0 ? colors.long : colors.short} sub="SOL agressif" />
        <Stat label="Liq. longs 1h" value={fmtCompact(liq?.long_usd)} color={colors.short} sub="observées, USD" />
        <Stat label="Liq. shorts 1h" value={fmtCompact(liq?.short_usd)} color={colors.long} sub="observées, USD" />
      </Row>
      {a ? (
        <>
          <ScoreBar title="Score LONG" value={a.scores.long} color={colors.long} />
          <ScoreBar title="Score SHORT" value={a.scores.short} color={colors.short} />
          <T muted size={10}>
            Score de confluence (couverture des données {a.scores.coverage_pct}%) — pas une probabilité.
          </T>
          <View style={{ marginTop: 8 }}>
            {a.signals.length ? (
              a.signals.map((s, i) => (
                <Row key={i}>
                  <Text style={{ color: s.direction === 'LONG' ? colors.long : colors.short, fontWeight: '800', marginRight: 6 }}>{s.direction}</Text>
                  <StatusBadge status={s.status} />
                  <Badge text={s.timeframe} />
                  <T muted size={12}>{label(s.strategy)} · {s.score.toFixed(0)}/100</T>
                </Row>
              ))
            ) : a.no_trade ? (
              <View>
                <Badge text="NO TRADE" color={colors.neutral} />
                <Bullets items={a.no_trade.why.slice(0, 3)} />
              </View>
            ) : null}
          </View>
          <T muted size={10} style={{ marginTop: 4 }}>Analyse il y a {timeAgo(a.generated_at)}</T>
        </>
      ) : null}
    </Card>
  );
}

function Compact({ item, live }: { item: DashboardItem; live?: number }) {
  const t = item.ticker;
  const a = item.analysis;
  return (
    <Card onPress={() => router.push(`/asset/${item.instrument}`)}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
        <View>
          <T style={{ fontWeight: '700' }}>{item.instrument.replace('-PERP', '').replace('-', ' / ')}</T>
          <T muted size={11}>{t?.venue ?? 'aucune source'}</T>
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <T mono size={16} style={{ fontWeight: '700' }}>{fmtPrice(live ?? t?.last)}</T>
          <Text style={{ color: (t?.change_24h_pct ?? 0) >= 0 ? colors.long : colors.short, fontSize: 12 }}>{fmtPct(t?.change_24h_pct)}</Text>
        </View>
      </View>
      {a ? (
        <Row style={{ marginTop: 6 }}>
          <TrendBadge trend={a.multi_timeframe.trend} />
          <Badge text={`L ${a.scores.long.toFixed(0)}`} color={colors.long} />
          <Badge text={`S ${a.scores.short.toFixed(0)}`} color={colors.short} />
          {a.signals.slice(0, 1).map((s, i) => (
            <Badge key={i} text={`${s.direction} ${s.status}`} color={s.direction === 'LONG' ? colors.long : colors.short} />
          ))}
        </Row>
      ) : null}
    </Card>
  );
}
