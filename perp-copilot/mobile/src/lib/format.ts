/** Pure formatting helpers (unit-tested with node --test). */

export function fmtPrice(x: number | null | undefined): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—';
  const abs = Math.abs(x);
  const digits = abs >= 1000 ? 1 : abs >= 100 ? 2 : abs >= 1 ? 3 : 5;
  return x.toLocaleString('fr-FR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtPct(x: number | null | undefined, digits = 2, sign = true): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—';
  const s = x.toFixed(digits).replace('.', ',');
  return `${sign && x > 0 ? '+' : ''}${s}%`;
}

export function fmtCompact(x: number | null | undefined): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—';
  const abs = Math.abs(x);
  const sign = x < 0 ? '-' : '';
  if (abs >= 1e9) return `${sign}${(abs / 1e9).toFixed(2)} Md`;
  if (abs >= 1e6) return `${sign}${(abs / 1e6).toFixed(2)} M`;
  if (abs >= 1e3) return `${sign}${(abs / 1e3).toFixed(1)} k`;
  return `${sign}${abs.toFixed(2)}`;
}

/** Funding rate (decimal per interval) -> "0,0100 %" */
export function fmtFunding(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) return '—';
  return `${(rate * 100).toFixed(4).replace('.', ',')} %`;
}

export function timeAgo(iso: string | number, now: number = Date.now()): string {
  const t = typeof iso === 'number' ? iso : Date.parse(iso);
  if (!Number.isFinite(t)) return '—';
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  if (s < 86400) return `${Math.floor(s / 3600)} h`;
  return `${Math.floor(s / 86400)} j`;
}

export function label(key: string): string {
  const map: Record<string, string> = {
    strong_bullish: 'Fortement haussier',
    bullish: 'Haussier',
    neutral: 'Neutre',
    bearish: 'Baissier',
    strong_bearish: 'Fortement baissier',
    aligned_bullish: 'UT alignées ↑',
    aligned_bearish: 'UT alignées ↓',
    conflicting: 'UT contradictoires',
    mixed: 'UT mitigées',
    trend_pullback: 'Pullback de tendance',
    breakout_retest: 'Breakout + retest',
    sweep_reversal: 'Sweep + retournement',
    range_reversion: 'Retour au range',
    uptrend: 'Tendance haussière',
    downtrend: 'Tendance baissière',
    consolidation: 'Consolidation',
    high_volatility: 'Forte volatilité',
    low_volatility: 'Faible volatilité',
    potential_breakout: 'Breakout potentiel',
    potential_breakdown: 'Breakdown potentiel',
    potential_reversal: 'Retournement potentiel',
    accumulation_hypothesis: 'Accumulation (hyp.)',
    distribution_hypothesis: 'Distribution (hyp.)',
  };
  return map[key] ?? key;
}

/** Risk/reward of a level vs entry & stop. */
export function riskReward(entry: number, stop: number, target: number): number {
  const risk = Math.abs(entry - stop);
  return risk > 0 ? Math.abs(target - entry) / risk : 0;
}
