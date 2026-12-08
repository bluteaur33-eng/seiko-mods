export type Ticker = {
  venue: string;
  symbol: string;
  market: string;
  last: number;
  mark: number | null;
  index: number | null;
  change_24h_pct: number | null;
  volume_24h_base: number | null;
  volume_24h_quote: number | null;
  funding_rate: number | null;
  funding_interval_h: number | null;
  open_interest: number | null;
  basis_pct: number | null;
  venue_kind: 'cex' | 'dex';
  ts: number;
};

export type SignalLite = { direction: 'LONG' | 'SHORT'; status: string; timeframe: string; score: number; strategy: string };

export type AnalysisSlim = {
  instrument: string;
  generated_at: number;
  multi_timeframe: { score: number; trend: string; alignment: string; bullish_tfs: string[]; bearish_tfs: string[]; htf_trend?: string; ltf_trend?: string };
  regime: { available: boolean; label: string; tags: string[]; volatility: string; character: string };
  scores: { long: number; short: number; coverage_pct: number; disclaimer: string };
  timeframes: Record<string, { timeframe: string; available: boolean; trend: string; trend_score: number; phases: string[] }>;
  signals: SignalLite[];
  no_trade: { status: string; why: string[]; advice: string } | null;
};

export type DashboardItem = {
  instrument: string;
  ticker: Ticker | null;
  analysis: AnalysisSlim | null;
  open_interest: number | null;
  oi_change_1h_pct: number | null;
  funding: Record<string, { rate: number; interval_h: number; rate_8h_equiv_pct: number; annualized_pct: number }> | null;
  cvd_15m_delta: number | null;
  flow_source: string | null;
  liquidations_1h: { long_usd: number; short_usd: number; count: number } | null;
};

export type SignalDetail = {
  direction: 'LONG' | 'SHORT';
  status: string;
  strategy: string;
  timeframe: string;
  entry_low: number;
  entry_high: number;
  stop_loss: number;
  take_profits: number[];
  tp_basis: string[];
  risk_reward: number[];
  score: number;
  score_detail: { direction_score: number; strategy_quality: number; regime_fit: number; regime_fit_why: string };
  justification: string[];
  contradictions: string[];
  invalidation: string[];
  trigger: string;
  price_at_detection: number;
  venue: string;
  instrument: string;
  disclaimer: string;
};

export type SignalRow = {
  id: number;
  instrument: string;
  venue: string;
  direction: 'LONG' | 'SHORT';
  status: string;
  strategy: string;
  timeframe: string;
  entry_low: number;
  entry_high: number;
  stop_loss: number;
  take_profits: number[];
  risk_reward: number[];
  score: number;
  active: boolean;
  closed_reason: string | null;
  created_at: string;
  updated_at: string;
  detail: SignalDetail;
};

export type AlertRow = { id: number; kind: string; instrument: string | null; priority: 'low' | 'medium' | 'high'; title: string; body: string; reason: string; read: boolean; created_at: string; data: any };

export type NewsRow = {
  id: number;
  source: string;
  url: string;
  title: string;
  summary: string;
  published_at: string;
  assets: string[];
  categories: string[];
  sentiment: 'bullish' | 'bearish' | 'neutral';
  importance: 'low' | 'medium' | 'high';
  reliability: 'low' | 'medium' | 'high';
  is_rumor: boolean;
  duplicates: string[];
  reaction: Record<string, any>;
};
