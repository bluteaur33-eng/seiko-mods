export const colors = {
  bg: '#07090D',
  card: '#0F131A',
  cardAlt: '#141A23',
  border: '#1E2632',
  text: '#E6EAF0',
  muted: '#8A94A6',
  faint: '#5B6576',
  long: '#22C55E',
  longDim: 'rgba(34,197,94,0.14)',
  short: '#EF4444',
  shortDim: 'rgba(239,68,68,0.14)',
  accent: '#3B82F6',
  warn: '#F59E0B',
  neutral: '#94A3B8',
};

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24 };
export const radius = 12;

export const font = {
  mono: { fontVariant: ['tabular-nums' as const] },
};

export function trendColor(trend?: string | null): string {
  if (!trend) return colors.neutral;
  if (trend.includes('bull')) return colors.long;
  if (trend.includes('bear')) return colors.short;
  return colors.neutral;
}

export function statusColor(status: string): string {
  switch (status) {
    case 'CONFIRMED':
      return colors.long;
    case 'SETUP':
      return colors.accent;
    case 'WATCH':
      return colors.warn;
    default:
      return colors.neutral;
  }
}
