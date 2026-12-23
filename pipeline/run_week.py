"""Weekly production run: ratings snapshot + base projections for the current week -> JSON for the sheet."""
import json, pickle, sys, numpy as np, pandas as pd, model as M
from teams import TEAMS

POSVAL = {'T': 0.5, 'G': 0.3, 'C': 0.35, 'OL': 0.35, 'WR': 0.45, 'TE': 0.3, 'RB': 0.2, 'FB': 0.05,
          'DE': 0.45, 'OLB': 0.35, 'DT': 0.3, 'NT': 0.25, 'LB': 0.2, 'ILB': 0.2, 'MLB': 0.2,
          'CB': 0.4, 'S': 0.3, 'FS': 0.3, 'SS': 0.3, 'DB': 0.3, 'K': 0.4, 'P': 0.1, 'LS': 0.05}
OFF = {'T', 'G', 'C', 'OL', 'WR', 'TE', 'RB', 'FB'}

def current_week(games, season):
    g = games[(games.season == season) & games.result.isna()]
    return int(g.week.min())

def main(season=2026, week=None):
    games = M.load_games()
    week = week or current_week(games, season)
    tg = pd.read_parquet(f'{M.DATA}/team_games.parquet'); qb = pd.read_parquet(f'{M.DATA}/qb_games.parquet')
    tg, qb = M.prep(tg, qb, games)
    R, Q = M.snapshot(tg, qb, season, week)
    gw = games[(games.season == season) & (games.week == week)].sort_values(['gameday', 'gametime'])
    gw_neutral = gw.copy(); gw_neutral['wind'] = np.nan; gw_neutral['temp'] = np.nan  # weather applied live in sheet
    rows = M.game_rows(gw_neutral, R, Q)
    pm = pickle.load(open(f'{M.DATA}/points_model.pkl', 'rb'))
    rows['pred'] = pm.predict(rows[M.FEATS])
    # Total bias correction: average (model total - actual total) over the last 256 graded walk-forward games.
    # Half is removed from each team, so the margin is unchanged and only the total moves.
    try:
        wf = pd.read_parquet(f'{M.DATA}/wf_preds.parquet').dropna(subset=['mt', 'total']).sort_values(['season', 'week'])
        bias = float((wf.mt - wf.total).tail(256).mean()) if len(wf) >= 64 else 0.0
    except Exception:
        bias = 0.0
    rows['pred'] = rows['pred'] - bias / 2
    coef = dict(zip(M.FEATS, pm[-1].coef_ / pm[0].scale_))
    # team points ratings: vs league-average opponent, neutral field
    base = rows[M.FEATS].mean() * 0
    def team_pts(t, side):
        x = base.copy()
        for m in M.METRICS:
            x['f_' + m] = R.loc[t, ('off_' if side == 'off' else 'def_') + m]
        x['pace'] = R.loc[t, 'all_plays'] - 65; x['passr'] = R.loc[t, 'pass_rate'] - 0.6 if side == 'off' else 0
        return float(pm.predict(pd.DataFrame([x])[M.FEATS])[0])
    avg = float(pm.predict(pd.DataFrame([base])[M.FEATS])[0])
    ratings = []
    for t in sorted(TEAMS):
        o = team_pts(t, 'off') - avg; d = team_pts(t, 'def') - avg
        ratings.append(dict(team=t, name=TEAMS[t][0], gp=int(R.loc[t, 'gp']), off_pts=o, def_pts=d, net=o - d,
                            off_epa=R.loc[t, 'off_epa'], def_epa=R.loc[t, 'def_epa'], off_pass=R.loc[t, 'off_pass_epa'],
                            def_pass=R.loc[t, 'def_pass_epa'], off_rush=R.loc[t, 'off_rush_epa'], def_rush=R.loc[t, 'def_rush_epa'],
                            off_sr=R.loc[t, 'off_sr'], def_sr=R.loc[t, 'def_sr'], off_expl=R.loc[t, 'off_expl'], def_expl=R.loc[t, 'def_expl'],
                            off_sack=R.loc[t, 'off_sack_rate'], def_sack=R.loc[t, 'def_sack_rate'], off_ppd=R.loc[t, 'off_ppd'],
                            def_ppd=R.loc[t, 'def_ppd'], pass_rate=R.loc[t, 'pass_rate'], plays=R.loc[t, 'all_plays'], qb_base=R.loc[t, 'qb_base']))
    # QB table
    qt = Q[Q.wd > 20].copy(); qt['team'] = qb.sort_values('idx').groupby('passer_player_id').posteam.last()
    qt = qt.sort_values('rating', ascending=False)
    qbs = [dict(name=n, team=t, rating=r, db=d) for n, t, r, d in zip(qt.name, qt.team, qt.rating, qt.db_season.fillna(0))]
    # injuries (Out / Doubtful), weighted by recent snap share incl. games missed
    inj = pd.read_csv(f'{M.DATA}/inj_{season}.csv'); inj = inj[(inj.week == week) & inj.report_status.isin(['Out', 'Doubtful', 'Questionable'])]
    sn = pd.read_csv(f'{M.DATA}/snaps_{season}.csv')
    injl = []
    for _, x in inj.iterrows():
        if x.position == 'QB':
            continue
        tw = sorted(sn[sn.team == x.team].week.unique())[-3:]
        ps = sn[(sn.team == x.team) & (sn.week.isin(tw)) & (sn.player == x.full_name)]
        pct = (ps.offense_pct.fillna(0) + ps.defense_pct.fillna(0)).sum() / max(len(tw), 1)
        if pct < 0.25:
            continue
        injl.append(dict(team=x.team, player=x.full_name, pos=x.position, status=x.report_status,
                         side='Off' if x.position in OFF else ('ST' if x.position in ('K', 'P', 'LS') else 'Def'), snap=round(min(pct, 1), 2)))
    # games
    out = []
    for _, x in gw.iterrows():
        h = rows[(rows.game_id == x.game_id) & (rows.side == 'home')].iloc[0]
        a = rows[(rows.game_id == x.game_id) & (rows.side == 'away')].iloc[0]
        hq = Q.loc[x.home_qb_id] if x.home_qb_id in Q.index else None
        aq = Q.loc[x.away_qb_id] if x.away_qb_id in Q.index else None
        rel = 1.0
        if min(h.gp_min, a.gp_min) < 4: rel *= 0.75
        for qq in (hq, aq):
            if qq is None or qq.wd < 150: rel *= 0.85
        why = []
        if abs(h.qb_adj) * coef['qb_adj'] > 1.5: why.append(f"{x.home_team} QB {h.qb_adj*coef['qb_adj']:+.1f}")
        if abs(a.qb_adj) * coef['qb_adj'] > 1.5: why.append(f"{x.away_team} QB {a.qb_adj*coef['qb_adj']:+.1f}")
        if abs(h.rest) >= 3: why.append(f"rest {x.home_team} {int(x.home_rest)}d vs {x.away_team} {int(x.away_rest)}d")
        if a.west_early: why.append(f"{x.away_team} west-coast early start")
        if x.div_game == 1: why.append('divisional')
        ht = TEAMS[x.home_team]
        out.append(dict(game_id=x.game_id, kickoff=f"{x.gameday} {x.gametime}", weekday=x.weekday,
                        away=x.away_team, home=x.home_team, away_name=TEAMS[x.away_team][0], home_name=ht[0],
                        away_qb=x.away_qb_name, home_qb=x.home_qb_name,
                        away_qb_r=None if aq is None else float(aq.rating), home_qb_r=None if hq is None else float(hq.rating),
                        base_away=float(a.pred), base_home=float(h.pred),
                        home_line=None if np.isnan(x.spread_line) else -float(x.spread_line),
                        total_line=None if np.isnan(x.total_line) else float(x.total_line),
                        away_ml=None if np.isnan(x.away_moneyline) else int(x.away_moneyline),
                        home_ml=None if np.isnan(x.home_moneyline) else int(x.home_moneyline),
                        roof=x.roof if isinstance(x.roof, str) else ht[4], lat=ht[1], lon=ht[2],
                        neutral=x.location == 'Neutral', rel=rel, why='; '.join(why),
                        away_rest=int(x.away_rest), home_rest=int(x.home_rest), div=int(x.div_game), tz=float(a.tz)))
    res = dict(season=season, week=week, games=out, ratings=ratings, qbs=qbs, injuries=injl,
               coef=dict(wind=coef['wind'], cold=coef['cold']), avg_pts=avg, total_bias=bias)
    json.dump(res, open(f'{M.DATA}/week.json', 'w'), default=float, indent=1)
    return res

if __name__ == '__main__':
    r = main(*[int(a) for a in sys.argv[1:]])
    for g in r['games']:
        print(g['away'], g['home'], round(g['base_away'], 1), round(g['base_home'], 1), 'mkt', g['home_line'], g['total_line'], round(g['rel'], 2), g['why'])
    print(len(r['injuries']), 'inj'); print(sorted(r['ratings'], key=lambda z: -z['net'])[:5])
