import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fmtCompact, fmtFunding, fmtPct, riskReward, timeAgo } from './format.ts';

test('fmtPct signs and handles missing values', () => {
  assert.equal(fmtPct(1.234), '+1,23%');
  assert.equal(fmtPct(-0.5, 1), '-0,5%');
  assert.equal(fmtPct(null), '—');
});

test('fmtCompact', () => {
  assert.equal(fmtCompact(1_500_000), '1.50 M');
  assert.equal(fmtCompact(-2_300), '-2.3 k');
  assert.equal(fmtCompact(undefined), '—');
});

test('fmtFunding shows percent with 4 decimals', () => {
  assert.equal(fmtFunding(0.0001), '0,0100 %');
});

test('timeAgo', () => {
  assert.equal(timeAgo(1_000, 61_000), '1 min');
  assert.equal(timeAgo('invalid'), '—');
});

test('riskReward', () => {
  assert.equal(riskReward(100, 98, 104), 2);
  assert.equal(riskReward(100, 100, 104), 0);
});
