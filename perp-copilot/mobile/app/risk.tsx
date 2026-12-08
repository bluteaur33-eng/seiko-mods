import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, TextInput, View } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { api } from '@/api/client';
import { Bullets, Button, Card, KV, Segmented, T } from '@/components/ui';
import { colors } from '@/theme';
import { fmtPrice } from '@/lib/format';

type Field = { key: string; label: string; def: string };
const FIELDS: Field[] = [
  { key: 'capital', label: 'Capital disponible (USD)', def: '' },
  { key: 'risk_pct', label: 'Risque par trade (%)', def: '1' },
  { key: 'entry', label: "Prix d'entrée", def: '' },
  { key: 'stop', label: 'Stop loss', def: '' },
  { key: 'tps', label: 'Take profits (séparés par des virgules)', def: '' },
  { key: 'leverage', label: 'Levier envisagé (optionnel)', def: '' },
  { key: 'taker_fee_pct', label: 'Frais taker (%)', def: '0.05' },
  { key: 'slippage_bps', label: 'Slippage (bps)', def: '2' },
  { key: 'funding_rate_pct', label: 'Funding par intervalle (%)', def: '0.01' },
  { key: 'funding_interval_h', label: 'Intervalle de funding (h)', def: '8' },
  { key: 'expected_hold_h', label: 'Durée de détention prévue (h)', def: '8' },
  { key: 'maintenance_margin_pct', label: 'Marge de maintenance du contrat (%)', def: '0.5' },
];

export default function Risk() {
  const p = useLocalSearchParams<{ direction?: string; entry?: string; stop?: string; tps?: string }>();
  const [dir, setDir] = useState<'long' | 'short'>(p.direction === 'short' ? 'short' : 'long');
  const [v, setV] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = Object.fromEntries(FIELDS.map((f) => [f.key, f.def]));
    if (p.entry) init.entry = Number(p.entry).toFixed(4);
    if (p.stop) init.stop = String(p.stop);
    if (p.tps) init.tps = String(p.tps);
    return init;
  });
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  const num = (k: string) => (v[k] === '' ? undefined : Number(v[k].replace(',', '.')));
  const calc = async () => {
    setErr(null);
    try {
      const body = {
        direction: dir,
        capital: num('capital'),
        risk_pct: num('risk_pct'),
        entry: num('entry'),
        stop: num('stop'),
        take_profits: v.tps ? v.tps.split(',').map((x) => Number(x.trim().replace(',', '.'))).filter((x) => x > 0) : [],
        leverage: num('leverage'),
        taker_fee_pct: num('taker_fee_pct'),
        slippage_bps: num('slippage_bps'),
        funding_rate_pct: num('funding_rate_pct'),
        funding_interval_h: num('funding_interval_h'),
        expected_hold_h: num('expected_hold_h'),
        maintenance_margin_pct: num('maintenance_margin_pct'),
      };
      setRes(await api('/api/risk/calculate', { method: 'POST', body: JSON.stringify(body) }));
    } catch (e: any) {
      setErr(e.message);
      setRes(null);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }} keyboardShouldPersistTaps="handled">
        <Segmented options={[{ v: 'long', l: 'LONG' }, { v: 'short', l: 'SHORT' }]} value={dir} onChange={setDir} />
        {FIELDS.map((f) => (
          <View key={f.key}>
            <T muted size={12}>{f.label}</T>
            <TextInput style={st.input} value={v[f.key]} onChangeText={(x) => setV((o) => ({ ...o, [f.key]: x }))} keyboardType={f.key === 'tps' ? 'numbers-and-punctuation' : 'decimal-pad'} />
          </View>
        ))}
        <Button title="Calculer" onPress={calc} />
        {err ? <T style={{ color: colors.short }}>{err}</T> : null}
        {res ? (
          <Card>
            <KV k="Montant risqué" v={`${res.risk_amount} $`} />
            <KV k="Taille indicative" v={`${res.quantity.toFixed(4)} unités`} />
            <KV k="Notionnel" v={`${res.notional} $`} />
            <KV k="Levier minimum pour cette taille" v={`${res.min_leverage_for_size}x`} />
            <KV k="Marge immobilisée (levier retenu)" v={`${res.margin_required} $ @ ${res.leverage_used_for_estimates}x`} />
            <KV k="Distance au stop" v={`${res.stop_distance_pct}%`} />
            <KV k="Perte max au stop (frais inclus)" v={`-${res.max_loss_at_stop} $`} color={colors.short} />
            <KV k="Frais aller-retour estimés" v={`${res.fees_round_trip_est} $`} />
            <KV k="Funding estimé" v={`${res.funding_cost_est} $`} />
            <KV k="Prix de liquidation estimé" v={fmtPrice(res.liquidation_price_est)} color={res.stop_before_liquidation ? colors.text : colors.short} />
            {res.take_profits.map((t: any, i: number) => (
              <KV key={i} k={`TP${i + 1} ${fmtPrice(t.price)}`} v={`+${t.net_pnl} $ · R/R net ${t.net_rr}`} color={colors.long} />
            ))}
            {res.warnings.length ? <Bullets items={res.warnings} color={colors.warn} /> : null}
            <Bullets items={res.notes} color={colors.muted} />
          </Card>
        ) : null}
        <T muted size={10} style={{ textAlign: 'center', marginVertical: 12 }}>
          Ce calculateur prépare une position que VOUS exécuterez sur votre exchange. Aucun levier élevé n'est recommandé.
        </T>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  input: { backgroundColor: colors.card, color: colors.text, borderRadius: 10, borderWidth: 1, borderColor: colors.border, padding: 10, marginTop: 2, marginBottom: 8 },
});
