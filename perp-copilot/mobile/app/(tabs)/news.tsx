import { useState } from 'react';
import { Linking, ScrollView, View } from 'react-native';
import { usePoll } from '@/hooks/useApi';
import { Badge, Card, ErrorBox, KV, Loading, Row, SectionTitle, Segmented, Stat, T } from '@/components/ui';
import { LineChart } from '@/components/charts';
import { colors } from '@/theme';
import { fmtCompact, fmtPct, timeAgo } from '@/lib/format';
import type { NewsRow } from '@/api/types';

type Filter = 'ALL' | 'SOL' | 'BTC' | 'ETH' | 'MACRO';

export default function NewsOnchain() {
  const [tab, setTab] = useState<'news' | 'onchain'>('news');
  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <Segmented options={[{ v: 'news', l: 'Actualités' }, { v: 'onchain', l: 'Solana on-chain' }]} value={tab} onChange={setTab} />
      {tab === 'news' ? <News /> : <Onchain />}
    </ScrollView>
  );
}

const sentColor = (s: string) => (s === 'bullish' ? colors.long : s === 'bearish' ? colors.short : colors.neutral);

function News() {
  const [f, setF] = useState<Filter>('ALL');
  const { data, error, loading, reload } = usePoll<NewsRow[]>(`/api/news?hours=72${f !== 'ALL' ? `&asset=${f}` : ''}`, 60_000);
  return (
    <View>
      <Segmented options={(['ALL', 'SOL', 'BTC', 'ETH', 'MACRO'] as Filter[]).map((v) => ({ v, l: v === 'ALL' ? 'Tout' : v }))} value={f} onChange={setF} />
      {error ? <ErrorBox message={error} onRetry={reload} /> : null}
      {loading && !data ? <Loading /> : null}
      {(data ?? []).map((n) => (
        <Card key={n.id} onPress={() => Linking.openURL(n.url)}>
          <Row>
            <Badge text={`importance ${n.importance}`} color={n.importance === 'high' ? colors.warn : colors.neutral} />
            <Badge text={n.sentiment} color={sentColor(n.sentiment)} />
            <Badge text={`fiabilité ${n.reliability}`} />
            {n.is_rumor ? <Badge text="RUMEUR / NON CONFIRMÉ" color={colors.warn} /> : null}
          </Row>
          <T style={{ fontWeight: '600' }}>{n.title}</T>
          {n.summary ? (
            <T muted size={12} style={{ marginTop: 4 }}>
              {n.summary.slice(0, 280)}
            </T>
          ) : null}
          <T muted size={11} style={{ marginTop: 4 }}>
            {n.source} · {new Date(n.published_at).toLocaleString('fr-FR')} · {n.assets.join(', ') || '—'} {n.categories.length ? `· ${n.categories.join(', ')}` : ''}
          </T>
          {Object.entries(n.reaction ?? {})
            .filter(([k]) => k !== 'classification_basis')
            .map(([asset, r]: [string, any]) => (
              <T key={asset} size={11} style={{ color: colors.accent }}>
                Réaction observée {asset}: 15m {fmtPct(r['15m'])} · 1h {fmtPct(r['1h'])} · 4h {fmtPct(r['4h'])}
              </T>
            ))}
          {n.duplicates?.length ? <T muted size={10}>+{n.duplicates.length} source(s) similaire(s) fusionnée(s)</T> : null}
          <T muted size={10}>Classification: {(n.reaction?.classification_basis ?? []).join('; ')}</T>
        </Card>
      ))}
      {data && !data.length ? <T muted>Aucune actualité.</T> : null}
      <T muted size={10} style={{ textAlign: 'center', marginVertical: 10 }}>
        Importance ≠ direction. Classification par règles transparentes; les rumeurs sont exclues du score.
      </T>
    </View>
  );
}

function Onchain() {
  const { data, error, loading, reload } = usePoll<any>('/api/onchain/solana', 120_000);
  if (loading && !data) return <Loading />;
  const e = data?.ecosystem;
  return (
    <View>
      <View>
        {error ? <ErrorBox message={error} onRetry={reload} /> : null}
        <SectionTitle>Écosystème Solana</SectionTitle>
        {e ? (
          <Card>
            <T muted size={11}>Source: {e.source} · {timeAgo(e.ts)}</T>
            <Row>
              <Stat label="TVL" value={`${fmtCompact(e.tvl_usd)} $`} sub={`7j ${fmtPct(e.tvl_change_7d_pct)}`} />
              <Stat label="Volume DEX 24h" value={`${fmtCompact(e.dex_volume_24h_usd)} $`} sub={`1j ${fmtPct(e.dex_volume_change_1d_pct)}`} />
            </Row>
            {e.tvl_series?.length ? <LineChart title="TVL 90 jours" values={e.tvl_series.map((p: any) => p.tvl)} format={fmtCompact} /> : null}
            {(e.top_dexs ?? []).map((d: any) => (
              <KV key={d.name} k={d.name} v={`${fmtCompact(d.volume_24h)} $`} />
            ))}
            {e.tvl_error || e.dex_error ? <T style={{ color: colors.warn }} size={11}>{e.tvl_error || e.dex_error}</T> : null}
          </Card>
        ) : (
          <T muted>Données on-chain pas encore disponibles.</T>
        )}
        <SectionTitle>Wallets surveillés</SectionTitle>
        <Card>
          {e?.watched_wallets_configured ? null : <T muted size={12}>Aucun wallet configuré (SOLANA_WATCH_WALLETS dans .env). Ajoutez uniquement des adresses que vous avez vérifiées.</T>}
          {(e?.watched_wallets ?? []).map((w: any) => (
            <KV key={w.address} k={w.label} v={`${fmtCompact(w.balance_sol)} SOL`} />
          ))}
          {(data?.wallet_moves ?? []).slice(0, 10).map((m: any, i: number) => (
            <KV key={i} k={`${m.wallet} (${m.direction})`} v={`${m.change_sol > 0 ? '+' : ''}${fmtCompact(m.change_sol)} SOL`} color={m.change_sol > 0 ? colors.long : colors.short} />
          ))}
          <T muted size={10}>Un transfert n'indique pas une intention d'achat ou de vente.</T>
        </Card>
      </View>
    </View>
  );
}
