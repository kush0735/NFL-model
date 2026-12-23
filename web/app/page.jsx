'use client';
import { useEffect, useMemo, useState } from 'react';
import { loadAppData, checkPassword, saveSecret } from '@/lib/data';
import { fo, pct, scoreColor, resColor, nick, picksOf, summarize, PAIRS, fmtStat, BE110, clv, clvSummary, fmtLine, isLean, topOf } from '@/lib/calc';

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
        {data && tab === 'model' && <Model meta={meta} keys={data.keys || {}} results={data.results || []} settings={settings} set={setSettings} />}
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
    value: (g) => (!!g.sp && !isLean(g)) || g.ous > 0,
    lean: (g) => g.best >= 2,
    top: (g) => !!topOf(g, cut),
  };
  const counts = Object.fromEntries(Object.keys(F).map((k) => [k, slate.filter(F[k]).length]));
  let list = slate.filter(F[filter]);
  if (sort === 'score') list = [...list].sort((a, b) => b.best - a.best);
  return (
    <>
      <div className="chips">
        {[['all', 'All'], ['value', 'Bets'], ['lean', 'Score 2+'], ['top', 'Top Picks']].map(([k, l]) => (
          <button key={k} className={'chip' + (filter === k ? ' on' : '')} onClick={() => setFilter(k)}>{l} {counts[k]}</button>
        ))}
      </div>
      <div className="row muted" style={{ fontSize: 12 }}>
        <span>{list.length} games · {counts.top} Top Picks</span>
        <button style={{ height: 32, color: 'var(--acc)', fontWeight: 600 }} onClick={() => setSort(sort === 'time' ? 'score' : 'time')}>Sort: {sort === 'time' ? 'Kickoff' : 'Best score'}</button>
      </div>
      {list.map((g) => {
        const b = scoreColor(g.best), top = topOf(g, cut);
        return (
          <button key={g.id} className="card game" onClick={() => onOpen(g.id)}>
            <div className="row" style={{ width: '100%' }}>
              <span className="sub">{g.k}</span>
              <span style={{ fontSize: 11, fontWeight: 700, padding: '3px 8px', borderRadius: 10, color: b[0], background: b[1] }}>Best {g.best.toFixed(1)}{top ? ' · Top Pick' : ''}</span>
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
            <div className="grid2" style={{ width: '100%' }}>
              <Tag text={g.sp ? (isLean(g) ? `${g.sp} · lean` : g.sp) : 'Spread: —'} color={isLean(g) ? scoreColor(0) : scoreColor(g.sps)} />
              <Tag text={g.ou || 'Total: —'} color={scoreColor(g.ous)} />
            </div>
          </button>
        );
      })}
      {list.length === 0 && <div className="card empty">No games match this filter. Top Picks need a spread score of {(cut - 1).toFixed(1)}+ or a total score of {cut.toFixed(1)}+.</div>}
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
            <div className="sub" style={{ textAlign: 'right', maxWidth: 150 }}>Info only, not a bet.<br />Moneyline value bets lost money in backtests.</div>
          </div>
          {picksOf(g, settings.kf, settings.bank).map((p) => {
            const s = scoreColor(p.score);
            return (
              <div className="card" key={p.key} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div className="row">
                  <div><div className="lbl">{p.type}{p.lean ? ' · LEAN' : ''}</div><div style={{ fontSize: 17, fontWeight: 700 }}>{p.label}</div></div>
                  <div className="score" style={{ color: s[0], background: s[1] }}><div style={{ fontSize: 9.5 }}>SCORE</div><div style={{ fontSize: 18, fontWeight: 700 }}>{p.score.toFixed(1)}</div></div>
                </div>
                <div className="grid3 sub">
                  <div>Chance<br /><b style={{ color: 'var(--text)', fontSize: 13 }}>{pct(p.p)}</b></div>
                  <div>Break-even<br /><b style={{ color: 'var(--text)', fontSize: 13 }}>{pct(p.be)}</b></div>
                  <div>Edge<br /><b style={{ fontSize: 13, color: p.edge > 0 ? 'var(--good)' : 'var(--bad)' }}>{(p.edge >= 0 ? '+' : '') + (p.edge * 100).toFixed(1)}%</b></div>
                </div>
                <div className="sub" style={{ borderTop: '1px solid var(--line2)', paddingTop: 8 }}>
                  {p.lean ? 'Lean only, no bet: spread picks scoring under 4 lost money in the backtest.' : p.stake > 0 ? `Suggested stake (${KF_TXT[settings.kf]} Kelly): $${p.stake}` : 'No stake: no edge at this price'}
                </div>
              </div>
            );
          })}
          <Situations g={g} />
          <Injuries g={g} injuries={data.meta?.injuries || []} />
          <Odds g={g} />
          {g.notes && <div className="card"><div className="lbl">Model notes</div><div style={{ marginTop: 4 }}>{g.notes}</div></div>}
        </>
      )}
      {sub === 'matchup' && <><Matchup g={g} rank={data.rank || {}} /><Splits g={g} splits={data.splits || {}} /></>}
      {sub === 'form' && <Form g={g} log={data.log || {}} h2h={data.h2h || {}} />}
    </>
  );
}

function Odds({ g }) {
  const o = g.odds;
  const fav = (sp) => (sp == null ? '—' : sp === 0 ? 'PK' : sp < 0 ? `${g.h} ${fmtLine(sp)}` : `${g.a} ${fmtLine(-sp)}`);
  if (!o) {
    return (
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div className="lbl">Odds</div>
        <div className="row"><span>Moneyline</span><b>{g.aml != null ? `${g.a} ${fo(g.aml)} · ${g.h} ${fo(g.hml)}` : '—'}</b></div>
        <div className="row"><span>Spread</span><b>{fav(g.mline)}</b></div>
        <div className="row"><span>Total</span><b>{g.mtot ?? '—'}</b></div>
        <div className="sub">No sportsbook prices yet for this game.</div>
      </div>
    );
  }
  const c = o.cons, op = o.open || {};
  const moved = (a, b) => a != null && b != null && Number(a) !== Number(b);
  const books = o.books;
  const best = (k) => Math.max(...books.filter((b) => b[k] != null).map((b) => b[k]));
  const bA = best('aml'), bH = best('hml');
  const spBest = { a: Math.max(...books.filter((b) => b.sp != null).map((b) => -b.sp)), h: Math.max(...books.filter((b) => b.sp != null).map((b) => b.sp)) };
  const hi = { color: 'var(--good)', fontWeight: 700 };
  const upd = o.ts ? new Date(o.ts).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' }) : '';
  return (
    <>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div className="row"><span className="lbl">Market · {c.n} books</span><span className="sub">{upd} ET</span></div>
        <div className="row"><span>Spread</span><b>{fav(c.sp)}{moved(op.sp, c.sp) && <span className="sub" style={{ fontWeight: 500 }}> · opened {fav(op.sp)}</span>}</b></div>
        <div className="row"><span>Total</span><b>{c.tot ?? '—'}{moved(op.tot, c.tot) && <span className="sub" style={{ fontWeight: 500 }}> · opened {op.tot}</span>}</b></div>
        <div className="row"><span>Moneyline</span><b>{c.aml != null ? `${g.a} ${fo(c.aml)} · ${g.h} ${fo(c.hml)}` : '—'}</b></div>
        {c.best_aml && (
          <div className="sub">Best ML: {g.a} {fo(c.best_aml.o)} at {c.best_aml.b} · {g.h} {fo(c.best_hml.o)} at {c.best_hml.b}</div>
        )}
      </div>
      <div className="card" style={{ padding: '8px 12px', overflowX: 'auto' }}>
        <table className="t">
          <thead><tr><th scope="col" style={{ width: '28%' }}>Book</th><th scope="col">{g.a} ML</th><th scope="col">{g.h} ML</th><th scope="col">{g.h} spread</th><th scope="col">Total</th></tr></thead>
          <tbody>
            {books.map((b) => (
              <tr key={b.b}>
                <th scope="row" style={{ fontWeight: 600 }}>{b.b}</th>
                <td style={b.aml === bA ? hi : null}>{b.aml != null ? fo(b.aml) : '—'}</td>
                <td style={b.hml === bH ? hi : null}>{b.hml != null ? fo(b.hml) : '—'}</td>
                <td style={b.sp != null && (b.sp === spBest.h || -b.sp === spBest.a) && b.sp !== c.sp ? hi : null}>{b.sp != null ? fmtLine(b.sp) : '—'}</td>
                <td>{b.tot ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="sub" style={{ marginTop: 6 }}>Green = best price or an off-market number worth shopping for.</div>
      </div>
    </>
  );
}

function Situations({ g }) {
  const F = g.flags;
  if (!F) return null;
  const o = g.odds, moved = o && o.open && o.cons && o.open.sp != null && o.cons.sp != null ? o.cons.sp - o.open.sp : 0;
  const teamName = (t) => (t === g.a ? g.an : g.hn) || t;
  const col = { edge: 'var(--good)', fade: 'var(--bad)', none: 'var(--muted)' };
  const lab = { edge: 'Holds up historically', fade: 'Fade historically', none: 'No reliable edge' };
  const sides = F.filter((f) => !f.info), info = F.filter((f) => f.info);
  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div className="lbl">Situation check</div>
      {sides.length === 0 && info.length === 0 && Math.abs(moved) < 1 && <div className="muted">No notable situations for this game.</div>}
      {sides.map((f, i) => (
        <div key={i} style={{ borderTop: i ? '1px solid var(--line2)' : 0, paddingTop: i ? 8 : 0 }}>
          <div className="row" style={{ alignItems: 'flex-start' }}>
            <span><b>{f.team}</b> · {f.text}</span>
            <span style={{ fontSize: 10.5, fontWeight: 700, whiteSpace: 'nowrap', color: col[f.verdict] }}>{lab[f.verdict]}</span>
          </div>
          <div className="sub">Teams in this spot covered {Math.round(f.cover * 1000) / 10}% of {f.n.toLocaleString()} games ({f.halves}: {Math.round(f.a * 100)}% / {Math.round(f.b * 100)}%)</div>
        </div>
      ))}
      {Math.abs(moved) >= 1 && (
        <div style={{ borderTop: sides.length ? '1px solid var(--line2)' : 0, paddingTop: sides.length ? 8 : 0 }}>
          <b>Line moved {Math.abs(moved).toFixed(1)} pts since it opened</b>
          <div className="sub">Toward {moved > 0 ? teamName(g.a) : teamName(g.h)}. Tracked through closing line value on the Results tab; no history to test yet.</div>
        </div>
      )}
      {info.map((f, i) => (
        <div key={'i' + i} style={{ borderTop: '1px solid var(--line2)', paddingTop: 8 }}>
          <b style={{ color: 'var(--acc)' }}>{f.text}</b>
          <div className="sub">{f.detail}</div>
        </div>
      ))}
      <div className="sub" style={{ borderTop: '1px solid var(--line2)', paddingTop: 8 }}>
        Backtested against the closing spread on every regular-season game since 2010. None of these spots, including classic "trap" spots, has beaten the line consistently in both halves of that history.
      </div>
    </div>
  );
}

function Injuries({ g, injuries }) {
  const W = { Out: 1, Doubtful: 1, Questionable: 0.33 };
  const list = injuries.filter((x) => x.team === g.a || x.team === g.h);
  const col = { Out: 'var(--bad)', Doubtful: 'var(--bad)', Questionable: '#FFD666' };
  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      <div className="lbl">Injuries in the numbers</div>
      {list.length === 0 && <div className="muted">No regulars listed yet. Reports come out Wednesday to Friday; the daily build picks them up.</div>}
      {[g.a, g.h].map((t) => {
        const L = list.filter((x) => x.team === t).sort((x, y) => W[y.status] * y.snap - W[x.status] * x.snap);
        if (!L.length) return null;
        const pts = t === g.a ? g.inj_a : g.inj_h;
        return (
          <div key={t} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div className="row"><b>{t}</b>{pts != null && <span className="sub">{Number(pts) <= 0 ? '' : '+'}{Number(pts).toFixed(1)} pts to {t}'s projection</span>}</div>
            {L.map((x) => (
              <div key={x.player} className="row" style={{ fontSize: 12 }}>
                <span>{x.player} <span className="muted">{x.pos}</span></span>
                <span><span style={{ color: col[x.status], fontWeight: 700 }}>{x.status}</span> <span className="muted">· {Math.round(x.snap * 100)}% snaps</span></span>
              </div>
            ))}
          </div>
        );
      })}
      <div className="sub">Regulars only (25%+ of snaps). Out and Doubtful count fully; Questionable counts one third, because Questionable regulars have played 72% of the time since 2018.</div>
    </div>
  );
}

function Splits({ g, splits }) {
  const [view, setView] = useState('venue');
  const A = splits[g.a], H = splits[g.h];
  if (!A || !H) return null;
  const a = view === 'venue' ? A.away : A.all, h = view === 'venue' ? H.home : H.all;
  if (!a || !h) return null;
  const rec = (x) => `${x.w}–${x.l}${x.t ? '–' + x.t : ''}`, ats = (x) => `${x.aw}–${x.al}${x.ap ? '–' + x.ap : ''}`;
  const sg = (v) => (v > 0 ? '+' : '') + v.toFixed(2);
  const rows = [
    ['Record', rec(a), rec(h)], ['Against the spread', ats(a), ats(h)],
    ['Points scored / game', a.pf.toFixed(1), h.pf.toFixed(1)], ['Points allowed / game', a.pa.toFixed(1), h.pa.toFixed(1)],
    ['Turnover margin / game', sg(a.tom), sg(h.tom)], ['Sacks / game', a.sacks.toFixed(1), h.sacks.toFixed(1)],
    ['Sacked / game', a.sacked.toFixed(1), h.sacked.toFixed(1)],
  ];
  if (view === 'all' && A.press && H.press) {
    rows.push(['Pressure allowed', (A.press.off_press * 100).toFixed(1) + '%', (H.press.off_press * 100).toFixed(1) + '%']);
    rows.push(['Pressure generated', (A.press.def_press * 100).toFixed(1) + '%', (H.press.def_press * 100).toFixed(1) + '%']);
    rows.push(['Blitz rate', (A.press.def_blitz * 100).toFixed(1) + '%', (H.press.def_blitz * 100).toFixed(1) + '%']);
  }
  return (
    <>
      <div className="row" style={{ padding: '6px 2px 0' }}>
        <b style={{ fontSize: 14 }}>Home and away</b>
        <div className="seg" style={{ gridTemplateColumns: 'repeat(2, minmax(0,1fr))', padding: 3 }}>
          {[['venue', 'This venue'], ['all', 'Season']].map(([k, l]) => <button key={k} className={view === k ? 'on' : ''} style={{ height: 30, padding: '0 10px' }} onClick={() => setView(k)}>{l}</button>)}
        </div>
      </div>
      <div className="card" style={{ padding: '8px 12px' }}>
        <table className="t">
          <thead><tr><th scope="col" style={{ width: '44%' }}></th><th scope="col" style={{ width: '28%' }}>{g.a} {view === 'venue' ? 'away' : ''}</th><th scope="col" style={{ width: '28%' }}>{g.h} {view === 'venue' ? 'home' : ''}</th></tr></thead>
          <tbody>{rows.map(([l, x, y]) => <tr key={l}><th scope="row" className="muted" style={{ fontWeight: 500 }}>{l}</th><td><b>{x}</b></td><td><b>{y}</b></td></tr>)}</tbody>
        </table>
        <div className="sub" style={{ marginTop: 6 }}>{view === 'venue' ? `${g.a} in ${a.g} road games, ${g.h} in ${h.g} home games.` : 'Whole season, home and away.'} Splits this small are mostly noise, so the model uses one league-wide home-field value and doesn't use these directly.</div>
      </div>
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
            {PAIRS.filter(([o, d]) => rank[O]['Off ' + o] && rank[D]['Def ' + d]).map(([o, d, l]) => {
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
  const cs = clvSummary(RS);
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
      {cs.n > 0 && (
        <div className="card row">
          <div><div className="lbl">Closing line value</div><div style={{ fontSize: 17, fontWeight: 700 }}>Beat the close {cs.beat} of {cs.n}</div></div>
          <div className="sub" style={{ textAlign: 'right' }}>{cs.same} same<br />{cs.worse} worse</div>
        </div>
      )}
      {[...RS].reverse().map((r) => (
        <div key={r.game_id} className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6, padding: '10px 12px' }}>
          <div className="row"><b>{r.game}</b><span className="sub">Wk {r.week} · {r.away_pts != null ? `Final ${r.away_pts}–${r.home_pts}` : 'Pending'}</span></div>
          <div className={r.ml ? 'grid3' : 'grid2'}>
            {r.ml && chip(`${r.ml} ML`, r.ml_res)}
            {chip(r.spread || '—', r.spread_res)}
            {chip(r.ou || '—', r.ou_res)}
          </div>
          <ClvLine r={r} />
          {r.top && <div style={{ fontSize: 11.5, color: resColor(r.top_res)[0] }}>Top Pick: {r.top} · {r.top_res === 'W' ? 'Won' : r.top_res === 'L' ? 'Lost' : r.top_res === 'P' ? 'Push' : 'Pending'}</div>}
        </div>
      ))}
      {RS.length === 0 && <div className="card empty">No games logged yet.</div>}
    </>
  );
}

function OddsKey({ saved, odds }) {
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState('');
  const [pw, setPw] = useState('');
  const [hasPw, setHasPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const [cur, setCur] = useState(saved);
  useEffect(() => { try { const v = localStorage.getItem('nfl-admin'); if (v) { setPw(v); setHasPw(true); } } catch {} }, []);
  const fmtDate = (t) => new Date(t).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' });

  async function submit() {
    const k = key.trim().replace(/^[`"']+|[`"']+$/g, '');
    const p = pw.trim().replace(/^[`"']+|[`"']+$/g, '');
    if (!k || !p) { setMsg({ bad: true, t: 'Enter the new key and your password.' }); return; }
    setBusy(true); setMsg({ t: 'Testing the key…' });
    try {
      const chk = await fetch('/api/odds-check', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ key: k }) }).then((r) => r.json());
      if (!chk.ok) { setMsg({ bad: true, t: chk.error || 'The Odds API rejected that key.' }); return; }
      if (!(await checkPassword(p))) { setMsg({ bad: true, t: 'Wrong password. Use the NFL_INGEST_TOKEN value from GitHub.' }); setHasPw(false); try { localStorage.removeItem('nfl-admin'); } catch {} return; }
      const res = await saveSecret(p, 'odds_api_key', k);
      try { localStorage.setItem('nfl-admin', p); } catch {}
      setHasPw(true);
      setCur({ last4: res.last4, updated_at: new Date().toISOString() });
      setKey(''); setOpen(false);
      setMsg({ t: `Saved. The key works${chk.remaining ? ` and has ${chk.remaining} credits left` : ''}. Odds refresh with the next build (daily 8:47 AM ET).` });
    } catch (e) {
      setMsg({ bad: true, t: e.message || 'Something went wrong. Try again.' });
    } finally { setBusy(false); }
  }

  const input = { width: '100%', height: 44, borderRadius: 10, border: '1px solid var(--line)', background: '#0E141B', color: 'var(--text)', padding: '0 12px', fontSize: 16 };
  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div className="row">
        <div>
          <div style={{ fontWeight: 600 }}>{cur ? `Key ending ${cur.last4}` : 'Using the GitHub secret'}</div>
          <div className="sub">{cur ? `Saved here ${fmtDate(cur.updated_at)} ET` : 'No key saved in the app yet'}{odds?.credits ? ` · ${odds.credits} credits at last build` : ''}</div>
        </div>
        {!open && <button className="chip" style={{ whiteSpace: 'nowrap', flexShrink: 0 }} onClick={() => { setOpen(true); setMsg(null); }}>Change key</button>}
      </div>
      {open && (
        <>
          <label className="sub" htmlFor="odds-key">New Odds API key</label>
          <input id="odds-key" style={input} value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" autoCapitalize="off" spellCheck={false} placeholder="Paste the key from the-odds-api.com" />
          {!hasPw ? (
            <>
              <label className="sub" htmlFor="odds-pw">Password (your NFL_INGEST_TOKEN). This phone remembers it.</label>
              <input id="odds-pw" type="password" style={input} value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="off" />
            </>
          ) : (
            <div className="row sub"><span>Password remembered on this phone</span>
              <button style={{ color: 'var(--acc)', fontWeight: 600, height: 32 }} onClick={() => { setPw(''); setHasPw(false); try { localStorage.removeItem('nfl-admin'); } catch {} }}>Forget</button></div>
          )}
          <div className="grid2">
            <button className="chip" style={{ height: 44, borderRadius: 10, textAlign: 'center' }} onClick={() => { setOpen(false); setKey(''); setMsg(null); }} disabled={busy}>Cancel</button>
            <button className="chip on" style={{ height: 44, borderRadius: 10, textAlign: 'center', opacity: busy ? 0.6 : 1 }} onClick={submit} disabled={busy}>{busy ? 'Working…' : 'Test and save'}</button>
          </div>
        </>
      )}
      {msg && <div style={{ fontSize: 12, color: msg.bad ? 'var(--bad)' : 'var(--good)' }} role="status">{msg.t}</div>}
    </div>
  );
}

function ClvLine({ r }) {
  const c = clv(r);
  const parts = [];
  const col = (v) => (v > 0 ? 'var(--good)' : v < 0 ? 'var(--bad)' : 'var(--muted)');
  if (c.sp != null) parts.push(['Spread', (c.sp >= 0 ? '+' : '') + c.sp.toFixed(1) + ' pts', c.sp]);
  if (c.ou != null) parts.push(['Total', (c.ou >= 0 ? '+' : '') + c.ou.toFixed(1) + ' pts', c.ou]);
  if (c.ml != null) parts.push(['ML', (c.ml >= 0 ? '+' : '') + (c.ml * 100).toFixed(1) + '%', c.ml]);
  if (!parts.length) return null;
  return (
    <div style={{ fontSize: 11.5 }} className="muted">
      CLV: {parts.map(([l, t, v], i) => <span key={l}>{i ? ' · ' : ''}{l} <b style={{ color: col(v) }}>{t}</b></span>)}
    </div>
  );
}

function Model({ meta, keys, results, settings, set }) {
  const ki = KF.indexOf(settings.kf);
  const all = summarize(results.filter((r) => r.away_pts != null))[3];
  const steppers = [
    { l: 'Bankroll', d: 'Used to size suggested stakes', v: '$' + settings.bank.toLocaleString(), dec: () => set({ bank: Math.max(100, settings.bank - 100) }), inc: () => set({ bank: settings.bank + 100 }) },
    { l: 'Stake size', d: 'Fraction of the Kelly stake', v: KF_TXT[settings.kf], dec: () => set({ kf: KF[Math.max(0, ki - 1)] }), inc: () => set({ kf: KF[Math.min(2, ki + 1)] }) },
    { l: 'Top Pick cutoff', d: 'Totals need this score; spreads 1 less', v: settings.cut.toFixed(1), dec: () => set({ cut: Math.max(1, settings.cut - 0.5) }), inc: () => set({ cut: Math.min(9, settings.cut + 0.5) }) },
  ];
  const S = meta.settings || {};
  const info = [
    ['Blend', `${Math.round(100 * (S.w_spread ?? 0.25))}% model · ${100 - Math.round(100 * (S.w_spread ?? 0.25))}% market`],
    ['Max model vs market gap', `${S.cap ?? 4} pts`],
    ['Total bias correction', `${meta.total_bias >= 0 ? '+' : ''}${meta.total_bias ?? 0} pts (auto)`],
    ['Backtest 2022–26: spread score 4+', '58% (137 picks)'],
    ['Backtest 2022–26: totals', '52%, near break-even'],
    ['Moneyline value bets', 'Off (−16.6% per bet in backtest)'],
    ['Live record, all bets', `${all.rec} (${all.pct})`],
    ['Injuries in this week\'s numbers', `${(meta.injuries || []).length} regulars out, doubtful or questionable`],
    ['Questionable players', 'Count one third (played 72% of the time since 2018)'],
    ['Pressure and blitz stats', 'Shown in Matchup; tested, no gain in the model'],
    ['Last refresh', meta.updated_text || '—'],
  ];
  const ok = ['#7EE08F', '#16321F'], warn = ['#FFD666', '#352E14'], off = ['#FF8A8A', '#3A1D22'];
  const sources = [
    ['Play-by-play (nflverse)', 'Ratings, rankings, game logs', 'Connected', ok],
    ['Injuries (nflverse)', 'Refreshed every morning', 'Connected', ok],
    ['Weather (Open-Meteo)', 'Kickoff forecast, outdoor games', 'Connected', ok],
    ['Odds API', meta.odds?.ok ? `${meta.odds.games} games priced${meta.odds.credits ? ` · ${meta.odds.credits} credits left` : ''}` : 'Prices by sportsbook, line movement, CLV',
      meta.odds?.ok ? 'Connected' : 'Not connected', meta.odds?.ok ? ok : off],
    ['Slate build', 'Daily 8:47 AM ET, Wednesday noon', 'Scheduled', warn],
    ['Closing lines', 'Captured ~30 min before each kickoff', meta.odds?.ok ? 'Scheduled' : 'Needs odds', meta.odds?.ok ? warn : off],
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
      <b style={{ fontSize: 14, padding: '6px 2px 0' }}>Odds API key</b>
      <OddsKey saved={keys.odds_api_key} odds={meta.odds} />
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
