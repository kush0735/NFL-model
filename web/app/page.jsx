'use client';
import { useEffect, useMemo, useState } from 'react';
import { loadAppData } from '@/lib/data';
import { fo, pct, scoreColor, resColor, nick, picksOf, summarize, PAIRS, fmtStat, BE110 } from '@/lib/calc';

const ICON = {
  slate: 'M4 6h16M4 12h16M4 18h10',
  results: 'M5 20V10M12 20V4M19 20v-7',
  model: 'M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6',
};
const KF = [0.125, 0.25, 0.5];
const KF_TXT = { 0.125: '⅛', 0.25: '¼', 0.5: '½' };

function useSettings() {
  const [s, setS] = useState({ bank: 1000, kf: 0.25, cut: 5 });
  useEffect(() => {
    try { const v = JSON.parse(localStorage.getItem('nfl-settings') || 'null'); if (v) setS((o) => ({ ...o, ...v })); } catch {}
  }, []);
  const update = (patch) => setS((o) => { const n = { ...o, ...patch }; try { localStorage.setItem('nfl-settings', JSON.stringify(n)); } catch {} return n; });
  return [s, update];
}

function Tag({ text, color }) {
  return <span className="tag" style={{ color: color[0], background: color[1] }}>{text}</span>;
}

export default function App() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const [tab, setTab] = useState('slate');
  const [gid, setGid] = useState(null);
  const [settings, setSettings] = useSettings();

  useEffect(() => {
    loadAppData().then(setData).catch((e) => setErr(e.message));
  }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [tab, gid]);

  const meta = data?.meta || {};
  const slate = data?.slate || [];
  const game = gid ? slate.find((g) => g.id === gid) : null;
  const inGame = tab === 'slate' && !!game;
  const title = inGame ? `${game.a} @ ${game.h}` : { slate: `Week ${meta.week ?? ''} slate`, results: 'Results', model: 'Model' }[tab];
  const subtitle = inGame ? game.k : { slate: meta.updated_text ? `Updated ${meta.updated_text} · ${slate.length} games` : 'Loading…', results: 'Every game graded after the final', model: 'Settings, health and data' }[tab];

  return (
    <div className="app">
      <header className="top">
        {inGame && (
          <button className="back" onClick={() => setGid(null)} aria-label="Back to slate">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>Slate
          </button>
        )}
        <div style={{ flex: 1, minWidth: 0 }}>
          <h1>{title}</h1>
          <div className="sub">{subtitle}</div>
        </div>
        <div className="sub" style={{ textAlign: 'right' }}>{meta.season ? `${meta.season} season` : ''}<br />{meta.week ? `Week ${meta.week}` : ''}</div>
      </header>
      <main className="main">
        {err && <div className="card err">Couldn't load data: {err}</div>}
        {!data && !err && <><div className="skel" /><div className="skel" /><div className="skel" /></>}
        {data && tab === 'slate' && !game && <Slate slate={slate} cut={settings.cut} onOpen={setGid} />}
        {data && inGame && <Game g={game} data={data} settings={settings} />}
        {data && tab === 'results' && <Results rows={data.results || []} />}
        {data && tab === 'model' && <Model meta={meta} results={data.results || []} settings={settings} set={setSettings} />}
      </main>
      <nav className="nav">
        {['slate', 'results', 'model'].map((k) => (
          <button key={k} className={tab === k ? 'on' : ''} onClick={() => { setTab(k); setGid(null); }} aria-label={k}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON[k]} /></svg>
            {k[0].toUpperCase() + k.slice(1)}
          </button>
        ))}
      </nav>
    </div>
  );
}

function Slate({ slate, cut, onOpen }) {
  const [filter, setFilter] = useState('all');
  const [sort, setSort] = useState('time');
  const F = {
    all: () => true,
    value: (g) => !!g.ml || g.spc > BE110 || g.ouc > BE110,
    lean: (g) => g.best >= 2,
    top: (g) => g.best >= cut,
  };
  const counts = Object.fromEntries(Object.keys(F).map((k) => [k, slate.filter(F[k]).length]));
  let list = slate.filter(F[filter]);
  if (sort === 'score') list = [...list].sort((a, b) => b.best - a.best);
  return (
    <>
      <div className="chips">
        {[['all', 'All'], ['value', 'Value'], ['lean', 'Leans 2+'], ['top', 'Top Picks']].map(([k, l]) => (
          <button key={k} className={'chip' + (filter === k ? ' on' : '')} onClick={() => setFilter(k)}>{l} {counts[k]}</button>
        ))}
      </div>
      <div className="row muted" style={{ fontSize: 12 }}>
        <span>{list.length} games · {counts.top} Top Picks</span>
        <button style={{ height: 32, color: 'var(--acc)', fontWeight: 600 }} onClick={() => setSort(sort === 'time' ? 'score' : 'time')}>Sort: {sort === 'time' ? 'Kickoff' : 'Best score'}</button>
      </div>
      {list.map((g) => {
        const b = scoreColor(g.best);
        return (
          <button key={g.id} className="card game" onClick={() => onOpen(g.id)}>
            <div className="row" style={{ width: '100%' }}>
              <span className="sub">{g.k}</span>
              <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 8px', borderRadius: 10, color: b[0], background: b[1] }}>Best {g.best.toFixed(1)}{g.top ? ' · Top Pick' : ''}</span>
            </div>
            <div className="teams">
              <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                <div className="row"><span><b style={{ fontSize: 15 }}>{g.a}</b> <span className="sub">{nick(g.an, g.a)}</span></span><b style={{ fontSize: 16 }}>{g.ba}</b></div>
                <div className="row"><span><b style={{ fontSize: 15 }}>{g.h}</b> <span className="sub">{nick(g.hn, g.h)}</span></span><b style={{ fontSize: 16 }}>{g.bh}</b></div>
              </div>
              <div className="lw">
                <span className="lbl">Likely winner</span>
                <b>{g.win} {Math.round(g.wp * 100)}%</b>
                <span className="sub">{g.bline} · O/U {g.mtot ?? '—'}</span>
              </div>
            </div>
            <div className="grid3" style={{ width: '100%' }}>
              <Tag text={g.ml ? `ML ${g.ml} ${fo(g.mlp)}` : 'ML: no value'} color={scoreColor(g.mls)} />
              <Tag text={g.sp || 'Spread: —'} color={scoreColor(g.sps)} />
              <Tag text={g.ou || 'Total: —'} color={scoreColor(g.ous)} />
            </div>
          </button>
        );
      })}
      {list.length === 0 && <div className="card empty">No games match this filter. Top Picks need a score of {cut.toFixed(1)} or more.</div>}
    </>
  );
}

function Game({ g, data, settings }) {
  const [sub, setSub] = useState('overview');
  const fav = g.mline == null ? '—' : g.mline === 0 ? 'PK' : `${g.mline < 0 ? g.h : g.a} -${Math.abs(g.mline).toFixed(1)}`;
  const pm = g.ph - g.pa;
  const wx = g.roof === 'indoor' ? 'Indoor' : `${Math.round(g.temp)}°F · wind ${g.wind} mph`;
  return (
    <>
      <div className="card">
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) auto minmax(0,1fr)', alignItems: 'center', gap: 8 }}>
          <div><div className="lbl">Away</div><div className="big" style={{ fontSize: 17, color: 'var(--away)' }}>{g.an}</div><div className="sub">{g.aqb}</div></div>
          <div style={{ textAlign: 'center' }}><div className="lbl">Blended</div><div className="big" style={{ fontSize: 30 }}><span style={{ color: 'var(--away)' }}>{g.ba}</span><span className="muted" style={{ fontSize: 20 }}> – </span><span style={{ color: 'var(--home)' }}>{g.bh}</span></div></div>
          <div style={{ textAlign: 'right' }}><div className="lbl">Home</div><div className="big" style={{ fontSize: 17, color: 'var(--home)' }}>{g.hn}</div><div className="sub">{g.hqb}</div></div>
        </div>
        <div className="sub" style={{ marginTop: 8, textAlign: 'center' }}>{g.k} · {wx}</div>
      </div>
      <div className="seg" style={{ gridTemplateColumns: 'repeat(3, minmax(0,1fr))' }}>
        {[['overview', 'Overview'], ['matchup', 'Matchup'], ['form', 'Form']].map(([k, l]) => (
          <button key={k} className={sub === k ? 'on' : ''} onClick={() => setSub(k)}>{l}</button>
        ))}
      </div>
      {sub === 'overview' && (
        <>
          <div className="card">
            <table className="t">
              <thead><tr><th scope="col" style={{ width: '25%' }}></th><th scope="col" style={{ width: '25%' }}>Model</th><th scope="col" style={{ width: '25%' }}>Market</th><th scope="col" style={{ width: '25%' }}>Blended</th></tr></thead>
              <tbody>
                <tr><th scope="row" className="muted" style={{ fontWeight: 500 }}>Score</th><td>{g.a} {Math.round(g.pa)}–{Math.round(g.ph)}</td><td>—</td><td><b>{g.a} {g.ba}–{g.bh}</b></td></tr>
                <tr><th scope="row" className="muted" style={{ fontWeight: 500 }}>Line</th><td>{pm >= 0 ? g.h : g.a} -{Math.abs(pm).toFixed(1)}</td><td>{fav}</td><td><b>{g.bline}</b></td></tr>
                <tr><th scope="row" className="muted" style={{ fontWeight: 500 }}>Total</th><td>{(g.pa + g.ph).toFixed(1)}</td><td>{g.mtot?.toFixed(1) ?? '—'}</td><td><b>{g.bt.toFixed(1)}</b></td></tr>
              </tbody>
            </table>
            <div className="sub" style={{ marginTop: 6 }}>Picks use the blended numbers: {Math.round(100 * (data.meta?.settings?.w_spread ?? 0.25))}% model, the rest market.</div>
          </div>
          <div className="card row">
            <div><div className="lbl">Likely winner</div><div style={{ fontSize: 18, fontWeight: 700 }}>{g.win} <span className="muted" style={{ fontWeight: 500, fontSize: 14 }}>wins {Math.round(g.wp * 100)}%</span></div></div>
            <div className="sub" style={{ textAlign: 'right' }}>Moneyline<br />{g.ml ? `Value: ${g.ml} ${fo(g.mlp)}` : 'No value at these prices'}</div>
          </div>
          {picksOf(g, settings.kf, settings.bank).map((p) => {
            const s = scoreColor(p.score);
            return (
              <div className="card" key={p.key} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div className="row">
                  <div><div className="lbl">{p.type}</div><div style={{ fontSize: 17, fontWeight: 700 }}>{p.label}</div></div>
                  <div className="score" style={{ color: s[0], background: s[1] }}><div style={{ fontSize: 9.5 }}>SCORE</div><div style={{ fontSize: 18, fontWeight: 700 }}>{p.score.toFixed(1)}</div></div>
                </div>
                <div className="grid3 sub">
                  <div>Chance<br /><b style={{ color: 'var(--text)', fontSize: 13 }}>{pct(p.p)}</b></div>
                  <div>Break-even<br /><b style={{ color: 'var(--text)', fontSize: 13 }}>{pct(p.be)}</b></div>
                  <div>Edge<br /><b style={{ fontSize: 13, color: p.edge > 0 ? 'var(--good)' : 'var(--bad)' }}>{(p.edge >= 0 ? '+' : '') + (p.edge * 100).toFixed(1)}%</b></div>
                </div>
                <div className="sub" style={{ borderTop: '1px solid var(--line2)', paddingTop: 8 }}>
                  {p.stake > 0 ? `Suggested stake (${KF_TXT[settings.kf]} Kelly): $${p.stake}` : 'No stake: no edge at this price'}
                </div>
              </div>
            );
          })}
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div className="lbl">Odds</div>
            <div className="row"><span>Moneyline</span><b>{g.aml != null ? `${g.a} ${fo(g.aml)} · ${g.h} ${fo(g.hml)}` : '—'}</b></div>
            <div className="row"><span>Spread</span><b>{fav}</b></div>
            <div className="row"><span>Total</span><b>{g.mtot ?? '—'}</b></div>
            <div className="sub">Consensus line. Prices from each sportsbook, line movement and closing line value appear here once the odds API is connected.</div>
          </div>
          {g.notes && <div className="card"><div className="lbl">Model notes</div><div style={{ marginTop: 4 }}>{g.notes}</div></div>}
        </>
      )}
      {sub === 'matchup' && <Matchup g={g} rank={data.rank || {}} />}
      {sub === 'form' && <Form g={g} log={data.log || {}} h2h={data.h2h || {}} />}
    </>
  );
}

function Matchup({ g, rank }) {
  const [side, setSide] = useState(0);
  const O = side === 0 ? g.a : g.h, D = side === 0 ? g.h : g.a;
  const rc = (r) => (r <= 8 ? 'var(--good)' : r >= 25 ? 'var(--bad)' : 'var(--text)');
  if (!rank[O] || !rank[D]) return <div className="card empty">Rankings not available yet.</div>;
  return (
    <>
      <div className="grid2">
        {[0, 1].map((i) => (
          <button key={i} className={'chip' + (side === i ? ' on' : '')} style={{ height: 40, borderRadius: 10, textAlign: 'center' }} onClick={() => setSide(i)}>
            {i === 0 ? `${g.a} O vs ${g.h} D` : `${g.h} O vs ${g.a} D`}
          </button>
        ))}
      </div>
      <div className="card" style={{ padding: '8px 12px' }}>
        <table className="t">
          <thead><tr><th scope="col" style={{ width: '34%' }}>{O} offense</th><th scope="col" style={{ width: '12%' }}>Rk</th><th scope="col" style={{ width: '22%' }}>{D} D</th><th scope="col" style={{ width: '12%' }}>Rk</th><th scope="col" style={{ width: '20%' }}>Edge</th></tr></thead>
          <tbody>
            {PAIRS.map(([o, d, l]) => {
              const ov = rank[O]['Off ' + o], dv = rank[D]['Def ' + d];
              const tie = ov[1] === dv[1], offE = ov[1] < dv[1], big = Math.abs(dv[1] - ov[1]) >= 10;
              return (
                <tr key={l}>
                  <td><div className="sub">{l}</div><b>{fmtStat('Off ' + o, ov[0])}</b></td>
                  <td style={{ fontWeight: 700, color: rc(ov[1]) }}>{ov[1]}</td>
                  <td><b>{fmtStat('Def ' + d, dv[0])}</b></td>
                  <td style={{ fontWeight: 700, color: rc(dv[1]) }}>{dv[1]}</td>
                  <td><span style={{ fontSize: 10.5, fontWeight: big ? 800 : 600, padding: '3px 6px', borderRadius: 8, whiteSpace: 'nowrap', color: tie ? 'var(--muted)' : offE ? 'var(--away)' : 'var(--home)', background: big ? '#2B3F57' : '#18212B' }}>{tie ? 'Even' : offE ? `${O} O` : `${D} D`}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="sub" style={{ padding: '0 4px' }}>Ranks out of 32, 1 = best. Green = top 8, red = bottom 8. A brighter edge tag means the ranks are 10+ apart.</div>
    </>
  );
}

function Form({ g, log, h2h }) {
  const [ft, setFt] = useState(0);
  const T = ft === 0 ? g.a : g.h;
  const L = log[T] || [];
  const wl = (x) => (x === 'W' ? 'var(--good)' : x === 'L' ? 'var(--bad)' : 'var(--muted)');
  const cnt = (i, v) => L.filter((r) => r[i] === v).length;
  const H = h2h[`${g.a} @ ${g.h}`] || [];
  return (
    <>
      <div className="grid2">
        {[0, 1].map((i) => (
          <button key={i} className={'chip' + (ft === i ? ' on' : '')} style={{ height: 40, borderRadius: 10, textAlign: 'center' }} onClick={() => setFt(i)}>{i === 0 ? g.a : g.h} last 10</button>
        ))}
      </div>
      <div className="card">
        <div style={{ display: 'flex', gap: 4, marginBottom: 8 }}>
          {[...L].reverse().map((r, i) => (
            <span key={i} style={{ flex: 1, height: 24, borderRadius: 5, fontSize: 11, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', color: resColor(r[3])[0], background: resColor(r[3])[1] }}>{r[3]}</span>
          ))}
        </div>
        <div className="sub" style={{ fontSize: 12, marginBottom: 6 }}>
          Oldest to newest · {cnt(3, 'W')}–{cnt(3, 'L')} straight up · {cnt(8, 'W')}–{cnt(8, 'L')}{cnt(8, 'P') ? '–' + cnt(8, 'P') : ''} ATS · {cnt(10, 'O')} overs, {cnt(10, 'U')} unders
        </div>
        <table className="t">
          <thead><tr><th scope="col" style={{ width: '10%' }}>Wk</th><th scope="col" style={{ width: '20%' }}>Opp</th><th scope="col" style={{ width: '24%' }}>Result</th><th scope="col" style={{ width: '16%' }}>Line</th><th scope="col" style={{ width: '10%' }}>ATS</th><th scope="col" style={{ width: '20%' }}>O/U</th></tr></thead>
          <tbody>
            {L.map((r, i) => (
              <tr key={i}>
                <td>{r[0]}</td><td>{r[2]}</td>
                <td style={{ fontWeight: 700, color: wl(r[3]) }}>{r[3]} {r[4]}</td>
                <td>{r[7] === '' || r[7] == null ? '—' : fo(Number(r[7]).toFixed(1))}</td>
                <td style={{ fontWeight: 700, color: wl(r[8]) }}>{r[8] || '—'}</td>
                <td>{r[10] ? `${r[10]} ${r[9]}` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card">
        <div className="lbl" style={{ marginBottom: 6 }}>Head-to-head · last 3 seasons</div>
        {H.length === 0 && <div className="muted">No meetings in the last 3 seasons.</div>}
        {H.map((r, i) => (
          <div key={i} className="row" style={{ padding: '6px 0', borderTop: '1px solid var(--line2)', fontSize: 12 }}>
            <span>{r[0]} wk {r[1]}</span><b>{r[2]}</b><span className="muted">ATS {r[4] || '—'} · {r[5] || ''}</span>
          </div>
        ))}
      </div>
    </>
  );
}

function Results({ rows }) {
  const weeks = useMemo(() => [...new Set(rows.map((r) => r.week))].sort((a, b) => a - b), [rows]);
  const [wk, setWk] = useState('all');
  const RS = rows.filter((r) => wk === 'all' || r.week === wk);
  const graded = RS.filter((r) => r.away_pts != null);
  const sum = summarize(graded);
  const opts = [['all', 'All'], ...weeks.slice(-3).map((w) => [w, `Wk ${w}`])];
  const chip = (t, x) => <Tag text={`${t} ${x || '·'}`} color={resColor(x)} />;
  return (
    <>
      <div className="seg" style={{ gridTemplateColumns: `repeat(${opts.length}, minmax(0,1fr))` }}>
        {opts.map(([k, l]) => <button key={k} className={wk === k ? 'on' : ''} onClick={() => setWk(k)}>{l}</button>)}
      </div>
      <div className="card" style={{ padding: '8px 12px' }}>
        <table className="t">
          <thead><tr><th scope="col" style={{ width: '34%' }}>Bet</th><th scope="col" style={{ width: '24%' }}>Record</th><th scope="col" style={{ width: '18%' }}>Win %</th><th scope="col" style={{ width: '24%' }}>Profit*</th></tr></thead>
          <tbody>
            {sum.map((r) => (
              <tr key={r.name}><td style={{ fontWeight: 600 }}>{r.name}</td><td>{r.rec}</td><td>{r.pct}</td>
                <td style={{ fontWeight: 700, color: r.pl >= 0 ? 'var(--good)' : 'var(--bad)' }}>{(r.pl >= 0 ? '+$' : '−$') + Math.abs(Math.round(r.pl))}</td></tr>
            ))}
          </tbody>
        </table>
        <div className="sub" style={{ marginTop: 6 }}>*Flat $100 per bet. Spreads and totals at −110.</div>
      </div>
      {[...RS].reverse().map((r) => (
        <div key={r.game_id} className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6, padding: '10px 12px' }}>
          <div className="row"><b>{r.game}</b><span className="sub">Wk {r.week} · {r.away_pts != null ? `Final ${r.away_pts}–${r.home_pts}` : 'Pending'}</span></div>
          <div className="grid3">
            {chip(r.ml ? `${r.ml} ML` : 'ML none', r.ml ? r.ml_res : 'P')}
            {chip(r.spread || '—', r.spread_res)}
            {chip(r.ou || '—', r.ou_res)}
          </div>
          {r.top && <div style={{ fontSize: 11.5, color: resColor(r.top_res)[0] }}>Top Pick: {r.top} · {r.top_res === 'W' ? 'Won' : r.top_res === 'L' ? 'Lost' : r.top_res === 'P' ? 'Push' : 'Pending'}</div>}
        </div>
      ))}
      {RS.length === 0 && <div className="card empty">No games logged yet.</div>}
    </>
  );
}

function Model({ meta, results, settings, set }) {
  const ki = KF.indexOf(settings.kf);
  const all = summarize(results.filter((r) => r.away_pts != null))[3];
  const steppers = [
    { l: 'Bankroll', d: 'Used to size suggested stakes', v: '$' + settings.bank.toLocaleString(), dec: () => set({ bank: Math.max(100, settings.bank - 100) }), inc: () => set({ bank: settings.bank + 100 }) },
    { l: 'Stake size', d: 'Fraction of the Kelly stake', v: KF_TXT[settings.kf], dec: () => set({ kf: KF[Math.max(0, ki - 1)] }), inc: () => set({ kf: KF[Math.min(2, ki + 1)] }) },
    { l: 'Top Pick cutoff', d: 'Minimum score to highlight a pick', v: settings.cut.toFixed(1), dec: () => set({ cut: Math.max(1, settings.cut - 0.5) }), inc: () => set({ cut: Math.min(9, settings.cut + 0.5) }) },
  ];
  const S = meta.settings || {};
  const info = [
    ['Blend', `${Math.round(100 * (S.w_spread ?? 0.25))}% model · ${100 - Math.round(100 * (S.w_spread ?? 0.25))}% market`],
    ['Max model vs market gap', `${S.cap ?? 4} pts`],
    ['Total bias correction', `${meta.total_bias >= 0 ? '+' : ''}${meta.total_bias ?? 0} pts (auto)`],
    ['Backtest 2021–26, 1,603 games', 'Totals 52.0% · Spread 50.2%'],
    ['Live record, all bets', `${all.rec} (${all.pct})`],
    ['Injuries in this week\'s numbers', `${(meta.injuries || []).length} players out or doubtful`],
    ['Last refresh', meta.updated_text || '—'],
  ];
  const ok = ['#7EE08F', '#16321F'], warn = ['#FFD666', '#352E14'], off = ['#FF8A8A', '#3A1D22'];
  const sources = [
    ['Play-by-play (nflverse)', 'Ratings, rankings, game logs', 'Connected', ok],
    ['Injuries (nflverse)', 'Refreshed every morning', 'Connected', ok],
    ['Weather (Open-Meteo)', 'Kickoff forecast, outdoor games', 'Connected', ok],
    ['Odds API', 'Prices by sportsbook, line movement, CLV', 'Not connected', off],
    ['Slate build', 'Daily 8:47 AM ET, Wednesday noon', 'Scheduled', warn],
    ['Lock and grade', 'Every 30 minutes', 'Scheduled', warn],
  ];
  return (
    <>
      <b style={{ fontSize: 14, padding: 2 }}>Your settings</b>
      {steppers.map((s) => (
        <div key={s.l} className="card row" style={{ padding: '10px 12px' }}>
          <div><div style={{ fontWeight: 600 }}>{s.l}</div><div className="sub">{s.d}</div></div>
          <div className="row" style={{ gap: 8 }}>
            <button className="step" onClick={s.dec} aria-label={`Decrease ${s.l}`}>−</button>
            <b style={{ minWidth: 54, textAlign: 'center' }}>{s.v}</b>
            <button className="step" onClick={s.inc} aria-label={`Increase ${s.l}`}>+</button>
          </div>
        </div>
      ))}
      <b style={{ fontSize: 14, padding: '6px 2px 0' }}>Model</b>
      <div className="card" style={{ padding: '4px 12px' }}>
        {info.map(([l, v]) => <div key={l} className="list-row"><span className="muted">{l}</span><b style={{ textAlign: 'right' }}>{v}</b></div>)}
      </div>
      <b style={{ fontSize: 14, padding: '6px 2px 0' }}>Data and schedule</b>
      <div className="card" style={{ padding: '4px 12px' }}>
        {sources.map(([l, d, s, c]) => (
          <div key={l} className="list-row" style={{ alignItems: 'center' }}>
            <div><div style={{ fontWeight: 600 }}>{l}</div><div className="sub">{d}</div></div>
            <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 8px', borderRadius: 8, whiteSpace: 'nowrap', color: c[0], background: c[1] }}>{s}</span>
          </div>
        ))}
      </div>
    </>
  );
}
