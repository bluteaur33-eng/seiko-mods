import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextStyle, View, ViewStyle } from 'react-native';
import { colors, radius, space, statusColor, trendColor } from '@/theme';
import { label } from '@/lib/format';

export function Card({ children, style, onPress }: { children: React.ReactNode; style?: ViewStyle; onPress?: () => void }) {
  const body = <View style={[s.card, style]}>{children}</View>;
  return onPress ? (
    <Pressable onPress={onPress} style={({ pressed }) => ({ opacity: pressed ? 0.8 : 1 })}>
      {body}
    </Pressable>
  ) : (
    body
  );
}

export function SectionTitle({ children, right }: { children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <View style={s.sectionRow}>
      <Text style={s.section}>{children}</Text>
      {right}
    </View>
  );
}

export function T({ children, style, muted, mono, size, onPress }: { children: React.ReactNode; style?: TextStyle; muted?: boolean; mono?: boolean; size?: number; onPress?: () => void }) {
  return (
    <Text onPress={onPress} style={[{ color: muted ? colors.muted : colors.text, fontSize: size ?? 14 }, mono && { fontVariant: ['tabular-nums'] }, style]}>
      {children}
    </Text>
  );
}

export function Stat({ label: l, value, color, sub }: { label: string; value: string; color?: string; sub?: string }) {
  return (
    <View style={s.stat}>
      <Text style={s.statLabel}>{l}</Text>
      <Text style={[s.statValue, color ? { color } : null]} numberOfLines={1} adjustsFontSizeToFit>
        {value}
      </Text>
      {sub ? <Text style={s.statSub}>{sub}</Text> : null}
    </View>
  );
}

export function Badge({ text, color = colors.neutral }: { text: string; color?: string }) {
  return (
    <View style={[s.badge, { borderColor: color, backgroundColor: color + '22' }]}>
      <Text style={[s.badgeText, { color }]}>{text}</Text>
    </View>
  );
}

export function TrendBadge({ trend }: { trend?: string | null }) {
  return <Badge text={label(trend ?? 'neutral')} color={trendColor(trend)} />;
}

export function StatusBadge({ status }: { status: string }) {
  return <Badge text={status} color={statusColor(status)} />;
}

/** Horizontal 0-100 bar. */
export function ScoreBar({ value, color, title }: { value: number; color: string; title: string }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <View style={{ marginVertical: 4 }}>
      <View style={s.rowBetween}>
        <Text style={s.statLabel}>{title}</Text>
        <Text style={[s.scoreNum, { color }]}>{v.toFixed(0)}/100</Text>
      </View>
      <View style={s.track}>
        <View style={[s.fill, { width: `${v}%`, backgroundColor: color }]} />
      </View>
    </View>
  );
}

export function Row({ children, style }: { children: React.ReactNode; style?: ViewStyle }) {
  return <View style={[s.row, style]}>{children}</View>;
}

export function KV({ k, v, color }: { k: string; v: string; color?: string }) {
  return (
    <View style={s.kv}>
      <Text style={s.kvK}>{k}</Text>
      <Text style={[s.kvV, color ? { color } : null]}>{v}</Text>
    </View>
  );
}

export function Bullets({ items, color }: { items: string[]; color?: string }) {
  if (!items?.length) return <T muted>—</T>;
  return (
    <View>
      {items.map((it, i) => (
        <Text key={i} style={[s.bullet, color ? { color } : null]}>
          • {it}
        </Text>
      ))}
    </View>
  );
}

export function Loading() {
  return (
    <View style={s.center}>
      <ActivityIndicator color={colors.accent} />
    </View>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <Card style={{ borderColor: colors.short }}>
      <T style={{ color: colors.short }}>Données indisponibles</T>
      <T muted size={12}>
        {message}
      </T>
      {onRetry ? (
        <Pressable onPress={onRetry} style={{ marginTop: 8 }}>
          <T style={{ color: colors.accent }}>Réessayer</T>
        </Pressable>
      ) : null}
    </Card>
  );
}

export function Button({ title, onPress, color = colors.accent, disabled }: { title: string; onPress: () => void; color?: string; disabled?: boolean }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [s.btn, { backgroundColor: color, opacity: disabled ? 0.4 : pressed ? 0.8 : 1 }]}
    >
      <Text style={s.btnText}>{title}</Text>
    </Pressable>
  );
}

export function Segmented<V extends string>({ options, value, onChange }: { options: { v: V; l: string }[]; value: V; onChange: (v: V) => void }) {
  return (
    <View style={s.seg}>
      {options.map((o) => (
        <Pressable key={o.v} onPress={() => onChange(o.v)} style={[s.segItem, value === o.v && s.segActive]}>
          <Text style={[s.segText, value === o.v && { color: colors.text }]}>{o.l}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export const s = StyleSheet.create({
  card: { backgroundColor: colors.card, borderRadius: radius, borderWidth: 1, borderColor: colors.border, padding: space.md, marginBottom: space.md },
  section: { color: colors.muted, fontSize: 12, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase' },
  sectionRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: space.md, marginBottom: space.sm },
  stat: { flex: 1, minWidth: 90, paddingVertical: 4 },
  statLabel: { color: colors.muted, fontSize: 11 },
  statValue: { color: colors.text, fontSize: 17, fontWeight: '600', fontVariant: ['tabular-nums'] },
  statSub: { color: colors.faint, fontSize: 10 },
  badge: { borderWidth: 1, borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2, alignSelf: 'flex-start', marginRight: 6, marginBottom: 4 },
  badgeText: { fontSize: 11, fontWeight: '700' },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between' },
  scoreNum: { fontSize: 12, fontWeight: '700', fontVariant: ['tabular-nums'] },
  track: { height: 6, borderRadius: 3, backgroundColor: colors.cardAlt, overflow: 'hidden', marginTop: 3 },
  fill: { height: 6, borderRadius: 3 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center' },
  kv: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 3 },
  kvK: { color: colors.muted, fontSize: 13 },
  kvV: { color: colors.text, fontSize: 13, fontWeight: '600', fontVariant: ['tabular-nums'] },
  bullet: { color: colors.text, fontSize: 13, marginVertical: 1.5, lineHeight: 18 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 40 },
  btn: { borderRadius: 10, paddingVertical: 12, alignItems: 'center', marginVertical: 6 },
  btnText: { color: '#fff', fontWeight: '700' },
  seg: { flexDirection: 'row', backgroundColor: colors.cardAlt, borderRadius: 8, padding: 2, marginBottom: space.sm },
  segItem: { flex: 1, paddingVertical: 6, alignItems: 'center', borderRadius: 6 },
  segActive: { backgroundColor: colors.border },
  segText: { color: colors.muted, fontSize: 12, fontWeight: '600' },
});
