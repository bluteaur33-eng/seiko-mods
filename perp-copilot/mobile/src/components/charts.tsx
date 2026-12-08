import React, { useMemo, useState } from 'react';
import { GestureResponderEvent, LayoutChangeEvent, Text, View } from 'react-native';
import Svg, { Line, Path, Rect, Text as SvgText } from 'react-native-svg';
import { colors } from '@/theme';
import { fmtPrice } from '@/lib/format';

export type OHLC = { t: number[]; o: number[]; h: number[]; l: number[]; c: number[]; v: number[] };
export type Level = { price: number; color: string; label: string; dashed?: boolean };
export type Zone = { low: number; high: number; color: string };

const PAD_R = 58;

function useWidth() {
  const [w, setW] = useState(0);
  return { w, onLayout: (e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width) };
}

/** Candlestick chart with volume, levels/zones overlay and a touch crosshair (drag to inspect). */
export function CandleChart({ data, height = 260, levels = [], zones = [], count = 80 }: { data: OHLC; height?: number; levels?: Level[]; zones?: Zone[]; count?: number }) {
  const { w, onLayout } = useWidth();
  const [cursor, setCursor] = useState<number | null>(null);
  const n = Math.min(count, data.c.length);
  const start = data.c.length - n;
  const sl = (a: number[]) => a.slice(start);
  const o = sl(data.o), h = sl(data.h), l = sl(data.l), c = sl(data.c), v = sl(data.v), t = sl(data.t);

  const geo = useMemo(() => {
    const visible = [...h, ...l, ...levels.map((x) => x.price), ...zones.flatMap((z) => [z.low, z.high])];
    const lo0 = Math.min(...l), hi0 = Math.max(...h);
    // include overlays only if they are reasonably close, so the chart stays readable
    const span = hi0 - lo0 || 1;
    const lo = Math.min(lo0, ...visible.filter((p) => p >= lo0 - span * 0.6));
    const hi = Math.max(hi0, ...visible.filter((p) => p <= hi0 + span * 0.6));
    const priceH = height * 0.78;
    const y = (p: number) => 6 + (1 - (p - lo) / (hi - lo || 1)) * (priceH - 12);
    const vmax = Math.max(...v) || 1;
    return { lo, hi, y, priceH, vmax };
  }, [data, height, levels, zones, n]);

  if (n < 2) return <Text style={{ color: colors.muted }}>Pas assez de données</Text>;
  const plotW = Math.max(0, w - PAD_R);
  const cw = plotW / n;
  const handle = (e: GestureResponderEvent) => {
    const x = e.nativeEvent.locationX;
    setCursor(Math.max(0, Math.min(n - 1, Math.floor(x / cw))));
  };
  const ci = cursor ?? n - 1;

  return (
    <View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', marginBottom: 4 }}>
        <Text style={{ color: colors.muted, fontSize: 11 }}>{new Date(t[ci]).toLocaleString('fr-FR', { day: '2-digit', hour: '2-digit', minute: '2-digit' })}</Text>
        <Text style={{ color: colors.text, fontSize: 11, fontVariant: ['tabular-nums'] }}>
          O {fmtPrice(o[ci])} H {fmtPrice(h[ci])} L {fmtPrice(l[ci])} C {fmtPrice(c[ci])}
        </Text>
      </View>
      <View
        onLayout={onLayout}
        style={{ height }}
        onStartShouldSetResponder={() => true}
        onMoveShouldSetResponder={() => true}
        onResponderGrant={handle}
        onResponderMove={handle}
        onResponderRelease={() => setCursor(null)}
        onResponderTerminationRequest={() => false}
      >
        {w > 0 && (
          <Svg width={w} height={height}>
            {zones.map((z, i) => (
              <Rect key={`z${i}`} x={0} width={plotW} y={geo.y(z.high)} height={Math.max(1, geo.y(z.low) - geo.y(z.high))} fill={z.color} opacity={0.18} />
            ))}
            {c.map((close, i) => {
              const up = close >= o[i];
              const col = up ? colors.long : colors.short;
              const x = i * cw + cw / 2;
              const bodyTop = geo.y(Math.max(o[i], close));
              const bodyH = Math.max(1, Math.abs(geo.y(o[i]) - geo.y(close)));
              const vh = (v[i] / geo.vmax) * (height - geo.priceH - 4);
              return (
                <React.Fragment key={i}>
                  <Line x1={x} x2={x} y1={geo.y(h[i])} y2={geo.y(l[i])} stroke={col} strokeWidth={1} />
                  <Rect x={x - cw * 0.35} width={Math.max(1, cw * 0.7)} y={bodyTop} height={bodyH} fill={col} />
                  <Rect x={x - cw * 0.35} width={Math.max(1, cw * 0.7)} y={height - vh} height={vh} fill={col} opacity={0.35} />
                </React.Fragment>
              );
            })}
            {levels.map((lv, i) => {
              const y = geo.y(lv.price);
              if (y < 0 || y > geo.priceH) return null;
              return (
                <React.Fragment key={`l${i}`}>
                  <Line x1={0} x2={plotW} y1={y} y2={y} stroke={lv.color} strokeWidth={1} strokeDasharray={lv.dashed ? '4,3' : undefined} />
                  <SvgText x={plotW + 3} y={y + 3} fill={lv.color} fontSize={9}>
                    {lv.label}
                  </SvgText>
                </React.Fragment>
              );
            })}
            {[geo.hi, (geo.hi + geo.lo) / 2, geo.lo].map((p, i) => (
              <SvgText key={`a${i}`} x={plotW + 3} y={geo.y(p) + 3} fill={colors.faint} fontSize={9}>
                {fmtPrice(p)}
              </SvgText>
            ))}
            {cursor !== null && (
              <>
                <Line x1={ci * cw + cw / 2} x2={ci * cw + cw / 2} y1={0} y2={height} stroke={colors.muted} strokeWidth={0.5} />
                <Line x1={0} x2={plotW} y1={geo.y(c[ci])} y2={geo.y(c[ci])} stroke={colors.muted} strokeWidth={0.5} />
              </>
            )}
          </Svg>
        )}
      </View>
    </View>
  );
}

/** Line series (CVD, OI, funding...). Zero line drawn when the series crosses 0. */
export function LineChart({ values, height = 90, color = colors.accent, title, format }: { values: number[]; height?: number; color?: string; title?: string; format?: (x: number) => string }) {
  const { w, onLayout } = useWidth();
  const [cursor, setCursor] = useState<number | null>(null);
  const vals = values.filter((x) => Number.isFinite(x));
  if (vals.length < 2) return <Text style={{ color: colors.muted, fontSize: 12 }}>{title}: données insuffisantes</Text>;
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const y = (p: number) => 4 + (1 - (p - lo) / (hi - lo || 1)) * (height - 8);
  const x = (i: number) => (i / (vals.length - 1)) * w;
  const d = vals.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p).toFixed(1)}`).join(' ');
  const ci = cursor ?? vals.length - 1;
  const fmt = format ?? ((z: number) => z.toFixed(2));
  const handle = (e: GestureResponderEvent) => setCursor(Math.max(0, Math.min(vals.length - 1, Math.round((e.nativeEvent.locationX / (w || 1)) * (vals.length - 1)))));
  return (
    <View style={{ marginVertical: 4 }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        {title ? <Text style={{ color: colors.muted, fontSize: 11 }}>{title}</Text> : <View />}
        <Text style={{ color, fontSize: 11, fontVariant: ['tabular-nums'] }}>{fmt(vals[ci])}</Text>
      </View>
      <View
        onLayout={onLayout}
        style={{ height }}
        onStartShouldSetResponder={() => true}
        onResponderGrant={handle}
        onResponderMove={handle}
        onResponderRelease={() => setCursor(null)}
      >
        {w > 0 && (
          <Svg width={w} height={height}>
            {lo < 0 && hi > 0 && <Line x1={0} x2={w} y1={y(0)} y2={y(0)} stroke={colors.border} strokeDasharray="3,3" />}
            <Path d={d} stroke={color} strokeWidth={1.6} fill="none" />
            {cursor !== null && <Line x1={x(ci)} x2={x(ci)} y1={0} y2={height} stroke={colors.muted} strokeWidth={0.5} />}
          </Svg>
        )}
      </View>
    </View>
  );
}

/** Horizontal bars: e.g. volume profile or order-book depth. */
export function HBars({ rows, height = 160, highlight }: { rows: { price: number; a: number; b?: number }[]; height?: number; highlight?: number }) {
  const { w, onLayout } = useWidth();
  if (!rows.length) return null;
  const max = Math.max(...rows.map((r) => r.a + (r.b ?? 0))) || 1;
  const bh = height / rows.length;
  return (
    <View onLayout={onLayout} style={{ height }}>
      {w > 0 && (
        <Svg width={w} height={height}>
          {rows.map((r, i) => {
            const wa = (r.a / max) * (w - 60);
            const wb = ((r.b ?? 0) / max) * (w - 60);
            const hl = highlight !== undefined && Math.abs(r.price - highlight) < 1e-9;
            return (
              <React.Fragment key={i}>
                <Rect x={60} y={i * bh} width={wa} height={Math.max(1, bh - 1)} fill={hl ? colors.warn : colors.long} opacity={0.6} />
                {r.b !== undefined && <Rect x={60 + wa} y={i * bh} width={wb} height={Math.max(1, bh - 1)} fill={colors.short} opacity={0.6} />}
                {i % Math.ceil(rows.length / 8) === 0 && (
                  <SvgText x={0} y={i * bh + bh} fill={colors.faint} fontSize={9}>
                    {fmtPrice(r.price)}
                  </SvgText>
                )}
              </React.Fragment>
            );
          })}
        </Svg>
      )}
    </View>
  );
}
