// Shared math and formatting, same rules as the pipeline and the old Google Sheet.
export const BE110 = 110 / 210;
// Backtest 2022-26: spread picks scoring 4+ won 56-62% every season; under 4 they lost. Totals need 5 for a Top Pick.
export const SPREAD_CUT = 4;
export const isLean = (g) => !!g.sp && g.sps < SPREAD_CUT;
export function topOf(g, cut) {
  const c = [];
  if (g.sp && g.sps >= cut - 1) c.push([g.sps, 1, g.sp]);
  if (g.ou && g.ous >= cut) c.push([g.ous, 0, g.ou]);
  c.sort((a, b) => b[0] - a[0] || b[1] - a[1]);
  return c.length ? c[0][2] : '';
}
export const fo = (o) => (o > 0 ? '+' + o : '' + o);
export const pct = (p, d = 1) => (p * 100).toFixed(d) + '%';
export const breakEven = (o) => (o < 0 ? -o / (100 - o) : 100 / (o + 100));
export const scoreColor = (v) => (v >= 7 ? ['#7EE08F', '#16321F'] : v >= 4 ? ['#FFD666', '#352E14'] : v > 0 ? ['#C3CCD6', '#1E2833'] : ['#8A96A3', '#18212B']);
export const resColor = (x) => (x === 'W' ? ['#7EE08F', '#16321F'] : x === 'L' ? ['#FF8A8A', '#3A1D22'] : ['#C3CCD6', '#1E2833']);
export const nick = (full, abbr) => (full ? full.split(' ').slice(-1)[0] : abbr);

export function kellyStake(p, odds, frac, bank) {
  const b = odds > 0 ? odds / 100 : 100 / -odds;
  const f = (b * p - (1 - p)) / b;
  return Math.max(0, Math.round(f * frac * bank));
}

export function picksOf(g, frac, bank) {
  const out = [];
  if (g.ml) out.push({ key: 'ml', type: 'MONEYLINE', label: `${g.ml} ${fo(g.mlp)}`, p: g.mlwp, o: g.mlp, score: g.mls });
  if (g.sp) out.push({ key: 'sp', type: 'SPREAD', label: g.sp, p: g.spc, o: -110, score: g.sps, lean: g.sps < SPREAD_CUT });
  if (g.ou) out.push({ key: 'ou', type: 'TOTAL', label: g.ou, p: g.ouc, o: -110, score: g.ous });
  return out.map((x) => {
    const be = breakEven(x.o), edge = x.p - be, stake = x.lean ? 0 : kellyStake(x.p, x.o, frac, bank);
    return { ...x, be, edge, stake };
  });
}

const profit = (res, o) => (res === 'W' ? (o > 0 ? o : 10000 / -o) : res === 'L' ? -100 : 0);

export function record(items) {
  let w = 0, l = 0, p = 0, pl = 0;
  for (const { res, odds } of items) {
    if (!res) continue;
    if (res === 'W') w++; else if (res === 'L') l++; else p++;
    pl += profit(res, odds);
  }
  return { w, l, p, pl, rec: `${w}–${l}${p ? '–' + p : ''}`, pct: w + l ? Math.round((100 * w) / (w + l)) + '%' : '—' };
}

export function summarize(rows) {
  const ml = rows.map((r) => ({ res: r.ml_res, odds: r.ml_price }));
  const sp = rows.map((r) => ({ res: r.spread_res, odds: -110 }));
  const ou = rows.map((r) => ({ res: r.ou_res, odds: -110 }));
  const top = rows.filter((r) => r.top).map((r) => ({ res: r.top_res, odds: r.top.endsWith(' ML') ? r.ml_price : -110 }));
  return [
    { name: 'Moneyline', ...record(ml) },
    { name: 'Spread', ...record(sp) },
    { name: 'Total', ...record(ou) },
    { name: 'All bets', ...record([...ml, ...sp, ...ou]) },
    { name: 'Top Picks', ...record(top) },
  ];
}

export const PAIRS = [
  ['Points/G', 'Points Allowed/G', 'Points'],
  ['Pass Yds/G', 'Pass Yds Allowed/G', 'Pass yds'],
  ['Rush Yds/G', 'Rush Yds Allowed/G', 'Rush yds'],
  ['EPA/Play', 'EPA/Play Allowed', 'EPA/play'],
  ['3rd Down %', '3rd Down % Allowed', '3rd down'],
  ['Red Zone TD %', 'Red Zone TD % Allowed', 'Red zone TD'],
  ['Turnovers/G', 'Takeaways/G', 'Turnovers vs takeaways'],
  ['Sacks Allowed/G', 'Sacks/G', 'Sacks'],
  ['Pressure Allowed %', 'Pressure %', 'Pressure (sacks, hits, hurries)'],
];

export function fmtStat(k, v) {
  if (v === '' || v == null) return '—';
  if (k.includes('%')) return (v * 100).toFixed(1) + '%';
  if (k.includes('EPA')) return (v >= 0 ? '+' : '') + Number(v).toFixed(3);
  return Number(v).toFixed(k.includes('Yds') || k.includes('Points') ? 1 : 2);
}

// Closing line value: positive = the locked pick beat the closing number.
export function clv(r) {
  const out = {};
  const [a, h] = r.game.split(' @ ');
  if (r.spread && r.close_sp != null) {
    const [team, line] = [r.spread.slice(0, r.spread.lastIndexOf(' ')), r.spread.slice(r.spread.lastIndexOf(' ') + 1)];
    const pick = line === 'PK' ? 0 : Number(line);
    const close = team === h ? Number(r.close_sp) : -Number(r.close_sp);
    out.sp = pick - close;
  }
  if (r.ou && r.close_tot != null) {
    const [side, line] = r.ou.split(' ');
    out.ou = side === 'Over' ? Number(r.close_tot) - Number(line) : Number(line) - Number(r.close_tot);
  }
  if (r.ml && r.ml_price != null && r.close_aml != null) {
    const close = r.ml === h ? r.close_hml : r.close_aml;
    out.ml = breakEven(close) - breakEven(r.ml_price);
  }
  return out;
}

export function clvSummary(rows) {
  const xs = [];
  for (const r of rows) {
    const c = clv(r);
    if (c.sp != null) xs.push(Math.sign(c.sp));
    if (c.ou != null) xs.push(Math.sign(c.ou));
    if (c.ml != null) xs.push(Math.sign(c.ml));
  }
  const beat = xs.filter((x) => x > 0).length, same = xs.filter((x) => x === 0).length;
  return { n: xs.length, beat, same, worse: xs.length - beat - same };
}

export const fmtLine = (x) => (x === 0 ? 'PK' : (x > 0 ? '+' : '') + Number(x).toFixed(1));
