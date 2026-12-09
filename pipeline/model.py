"""Ratings snapshots (opponent-adjusted, recency weighted), QB ratings, game features, points model."""
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge
from teams import TEAMS, ALIAS

import os
DATA = os.environ.get('NFL_DATA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data'))
P = dict(hl=10.0, prev_season=0.6, alpha=40.0, qb_n0=250.0, qb_prior=-0.02)
METRICS = ['ppd', 'epa', 'pass_epa', 'rush_epa', 'sr', 'early_epa', 'expl', 'sack_rate']

def widx(season, week):
    return (season - 2018) * 24 + week

def load_games():
    g = pd.read_csv(f'{DATA}/games.csv')
    g = g[(g.season >= 2018)].copy()
    for c in ['away_team', 'home_team']:
        g[c] = g[c].replace(ALIAS)
    g['idx'] = widx(g.season, g.week)
    return g

def decay_w(age_weeks, season_gap):
    return 0.5 ** (age_weeks / P['hl']) * (P['prev_season'] ** season_gap)

def snapshot(tg, qb, season, week):
    """Ratings using only games strictly before (season, week)."""
    t = widx(season, week)
    d = tg[tg.idx < t].copy()
    d = d[d.idx >= t - 60]
    gap = season - d.season
    # in-season age counts weeks; offseason handled by prev_season factor
    d['w'] = decay_w(np.where(gap == 0, t - d.idx, (week - 1) + np.maximum(0, 18 - d.week)), gap)
    teams = sorted(TEAMS)
    ti = {k: i for i, k in enumerate(teams)}
    d = d[d.posteam.isin(ti) & d.defteam.isin(ti)]
    n = len(teams)
    X = np.zeros((len(d), 2 * n + 1))
    X[np.arange(len(d)), d.posteam.map(ti).values] = 1
    X[np.arange(len(d)), n + d.defteam.map(ti).values] = 1
    X[:, -1] = d.is_home.values
    out = pd.DataFrame(index=teams)
    for m in METRICS:
        y = d[m].values
        base_n = d.pass_n if m in ('pass_epa', 'sack_rate') else (d.plays - d.pass_n if m == 'rush_epa' else d.plays)
        sw = d.w.values * base_n.values
        ok = ~np.isnan(y)
        r = Ridge(alpha=P['alpha'] * (sw[ok].mean() if ok.any() else 1)).fit(X[ok], y[ok], sample_weight=sw[ok])
        out['off_' + m] = r.coef_[:n]
        out['def_' + m] = r.coef_[n:2 * n]
    # raw tendencies (recency weighted means)
    for m in ['pass_rate', 'all_plays', 'drives']:
        s = d.groupby('posteam').apply(lambda x: np.average(x[m], weights=x.w), include_groups=False)
        out[m] = s
    gp = d[d.season == season].groupby('posteam').size()
    out['gp'] = gp.reindex(teams).fillna(0)
    # QB ratings
    q = qb[(qb.idx < t) & (qb.idx >= t - 100)].copy()
    qgap = season - q.season
    q['w'] = decay_w(np.where(qgap == 0, t - q.idx, (week - 1) + np.maximum(0, 18 - q.week)), qgap) * 0.6 + 0.4 * 0.5 ** (qgap)  # QBs: slower decay
    q['wd'] = q.w * q.db
    agg = q.groupby('passer_player_id').agg(wd=('wd', 'sum'), s=('qepa', lambda x: 0))
    agg['s'] = q.assign(v=q.wd * q.qepa).groupby('passer_player_id').v.sum()
    agg['rating'] = (agg.s + P['qb_n0'] * P['qb_prior']) / (agg.wd + P['qb_n0'])
    agg['name'] = q.groupby('passer_player_id').name.last()
    agg['db_season'] = q[q.season == season].groupby('passer_player_id').db.sum()
    # team QB baseline = rating mix of QBs behind the team's weighted dropbacks (same decay as team)
    dq = qb[(qb.idx < t) & (qb.idx >= t - 60)].copy()
    dgap = season - dq.season
    dq['w'] = decay_w(np.where(dgap == 0, t - dq.idx, (week - 1) + np.maximum(0, 18 - dq.week)), dgap) * dq.db
    dq['r'] = dq.passer_player_id.map(agg.rating)
    base = dq.groupby('posteam').apply(lambda x: np.average(x.r, weights=x.w), include_groups=False)
    out['qb_base'] = base.reindex(teams)
    return out, agg

def prep(tg, qb, games):
    gm = games[['game_id', 'home_team', 'idx']]
    tg = tg.merge(gm, on='game_id', how='left')
    tg['is_home'] = (tg.posteam == tg.home_team).astype(float)
    sc = games.set_index('game_id')[['home_score', 'away_score']]
    tg = tg.join(sc, on='game_id')
    tg['ppd'] = np.where(tg.is_home == 1, tg.home_score, tg.away_score) / tg.drives.clip(lower=6)
    qb = qb.merge(gm[['game_id', 'idx']], on='game_id', how='left')
    return tg, qb

def game_rows(g, R, Q):
    """Two rows per game: team T scoring vs opponent O."""
    rows = []
    for _, x in g.iterrows():
        for side in ('home', 'away'):
            T = x[f'{side}_team']; O = x['away_team' if side == 'home' else 'home_team']
            if T not in R.index or O not in R.index:
                continue
            rt, ro = R.loc[T], R.loc[O]
            qbid = x[f'{side}_qb_id']
            qr = Q.rating.get(qbid, np.nan) if isinstance(qbid, str) else np.nan
            if np.isnan(qr):
                qr = P['qb_prior'] - 0.04  # unknown / new QB
            r = {'game_id': x.game_id, 'side': side, 'team': T, 'opp': O}
            for m in METRICS:
                r['f_' + m] = rt['off_' + m] + ro['def_' + m]
            r['qb_adj'] = qr - (rt.qb_base if not np.isnan(rt.qb_base) else qr)
            r['qb_rating'] = qr
            r['pace'] = (rt.all_plays + ro.all_plays) / 2 - 65
            r['passr'] = rt.pass_rate - 0.6
            neutral = x.location == 'Neutral'
            r['home'] = 0.0 if neutral else (1.0 if side == 'home' else -1.0)
            rest_t = x.home_rest if side == 'home' else x.away_rest
            rest_o = x.away_rest if side == 'home' else x.home_rest
            r['rest'] = np.clip(rest_t - rest_o, -7, 7)
            r['bye'] = float(rest_t >= 13) - float(rest_o >= 13)
            r['div'] = float(x.div_game == 1)
            outdoor = x.roof in ('outdoors', 'open')
            wind = x.wind if outdoor and not np.isnan(x.wind) else 0.0
            temp = x.temp if outdoor and not np.isnan(x.temp) else 65.0
            r['wind'] = max(0.0, wind - 8)
            r['cold'] = max(0.0, 40 - temp)
            r['dome'] = float(not outdoor)
            # travel: away team body clock (west team in early ET game)
            tz_t = TEAMS[T][3]; tz_h = TEAMS[x.home_team][3]
            early = str(x.gametime) < '14:00'
            r['tz'] = (tz_h - tz_t) if side == 'away' else 0.0
            r['west_early'] = float(side == 'away' and tz_t <= -2 and tz_h == 0 and early)
            r['altitude'] = float(side == 'away' and x.home_team == 'DEN')
            r['gp_min'] = min(rt.gp, ro.gp)
            pts = x.home_score if side == 'home' else x.away_score
            r['pts'] = pts
            rows.append(r)
    return pd.DataFrame(rows)

FEATS = ['f_ppd', 'f_epa', 'f_pass_epa', 'f_rush_epa', 'f_sr', 'f_early_epa', 'f_expl', 'f_sack_rate', 'qb_adj',
         'pace', 'passr', 'home', 'rest', 'bye', 'div', 'wind', 'cold', 'dome', 'tz', 'west_early', 'altitude']

def build_all(seasons=range(2019, 2027)):
    tg = pd.read_parquet(f'{DATA}/team_games.parquet'); qb = pd.read_parquet(f'{DATA}/qb_games.parquet')
    games = load_games()
    tg, qb = prep(tg, qb, games)
    allrows = []; snaps = {}
    for s in seasons:
        for w in sorted(games[games.season == s].week.unique()):
            gw = games[(games.season == s) & (games.week == w)]
            R, Q = snapshot(tg, qb, s, w)
            snaps[(s, w)] = (R, Q)
            gr = game_rows(gw, R, Q)
            gr['season'] = s; gr['week'] = w
            allrows.append(gr)
    return pd.concat(allrows, ignore_index=True), games, snaps
