"""Home/away splits, pressure rates and the per-game situation check.

Situation records are the cover rates against the closing spread for every regular-season team-game,
measured on 2026-12-23 data (games.csv 2010-2026, play-by-play 2018-2026). A spot is marked as an edge
only if it covered 53%+ overall AND 52.4%+ (break-even at -110) in both halves of the history.
None did, so every spot is shown as information with its real record.
"""
import numpy as np, pandas as pd

# key: (label, cover, games, first half, second half, halves label)
STATS = {
    'short_rest':   ('Short rest vs a rested opponent (6 days or fewer vs 9+)', .490, 98, .511, .471, '2010-17 / 2018-26'),
    'off_bye':      ('Coming off a bye', .495, 527, .516, .477, '2010-17 / 2018-26'),
    'opp_off_bye':  ('Opponent coming off a bye', .505, 527, .484, .523, '2010-17 / 2018-26'),
    'road_fav_big_win': ('Road favorite after a 17+ point win (letdown spot)', .493, 292, .483, .503, '2010-17 / 2018-26'),
    'fav_big_win':  ('Favorite after a 17+ point win', .483, 691, .479, .487, '2010-17 / 2018-26'),
    'dog_big_loss': ('Underdog after a 17+ point loss (bounce-back)', .522, 718, .511, .532, '2010-17 / 2018-26'),
    'div_dog':      ('Divisional underdog', .517, 1568, .499, .532, '2010-17 / 2018-26'),
    'home_dog':     ('Home underdog', .500, 1597, .493, .504, '2010-17 / 2018-26'),
    'home_fav_10':  ('Home favorite of 10+', .510, 412, .508, .512, '2010-17 / 2018-26'),
    'road_dog_7':   ('Road underdog of 7+', .499, 907, .496, .503, '2010-17 / 2018-26'),
    'west_early':   ('West Coast team in a 1 PM ET road game', .558, 233, .515, .588, '2010-17 / 2018-26'),
    'fav_failed':   ('Favorite that missed the cover by 10+ last week', .505, 732, .509, .503, '2010-17 / 2018-26'),
    'lucky':        ('Record much better than point differential', .484, 438, .494, .477, '2010-17 / 2018-26'),
    'unlucky':      ('Record much worse than point differential', .483, 393, .512, .462, '2010-17 / 2018-26'),
    'to_plus':      ('Turnover margin +0.75 a game or better', .541, 329, .521, .557, '2018-21 / 2022-26'),
    'to_minus':     ('Turnover margin -0.75 a game or worse', .500, 312, .503, .497, '2018-21 / 2022-26'),
}
BE = 0.524
WEST = {'ARI', 'LA', 'LAC', 'SF', 'SEA', 'LV'}
EAST = {'NE', 'NYJ', 'NYG', 'BUF', 'MIA', 'PHI', 'PIT', 'BAL', 'WAS', 'CAR', 'ATL', 'JAX', 'TB', 'CLE', 'CIN', 'DET', 'IND'}


def verdict(cover, a, b):
    if cover >= 0.53 and min(a, b) >= BE:
        return 'edge'
    if cover <= 0.47 and max(a, b) <= 1 - BE:
        return 'fade'
    return 'none'


def _team_rows(games, season):
    g = games[(games.season == season) & (games.game_type == 'REG')].copy()
    out = []
    for home in (True, False):
        out.append(pd.DataFrame({
            'game_id': g.game_id, 'week': g.week, 'home': home,
            'team': g.home_team if home else g.away_team, 'opp': g.away_team if home else g.home_team,
            'pf': g.home_score if home else g.away_score, 'pa': g.away_score if home else g.home_score,
            'line': g.spread_line if home else -g.spread_line, 'rest': g.home_rest if home else g.away_rest,
            'orest': g.away_rest if home else g.home_rest, 'div': g.div_game, 'gametime': g.gametime}))
    t = pd.concat(out).sort_values(['team', 'week']).reset_index(drop=True)
    t['margin'] = t.pf - t.pa
    t['ats'] = np.sign(t.margin - t.line)
    return t


def _turnovers_sacks(pbp):
    p = pbp[pbp.season_type == 'REG']
    give = p.groupby(['game_id', 'posteam']).apply(lambda d: d.interception.sum() + d.fumble_lost.sum(), include_groups=False).rename('give')
    sk = p.groupby(['game_id', 'posteam']).sack.sum().rename('sacked')
    return pd.concat([give, sk], axis=1).reset_index().rename(columns={'posteam': 'team'})


def splits(games, pbp, adv_pass, season):
    t = _team_rows(games, season)
    played = t[t.pf.notna()].merge(_turnovers_sacks(pbp), on=['game_id', 'team'], how='left')
    opp = played[['game_id', 'team', 'give', 'sacked']].rename(columns={'team': 'opp', 'give': 'tk', 'sacked': 'sacks'})
    played = played.merge(opp, on=['game_id', 'opp'], how='left')
    pr = _pressure(adv_pass)
    res = {}
    for team, d in played.groupby('team'):
        row = {}
        for venue, v in (('home', d[d.home]), ('away', d[~d.home]), ('all', d)):
            n = len(v)
            if not n:
                row[venue] = None
                continue
            row[venue] = dict(
                g=n, w=int((v.margin > 0).sum()), l=int((v.margin < 0).sum()), t=int((v.margin == 0).sum()),
                aw=int((v.ats > 0).sum()), al=int((v.ats < 0).sum()), ap=int((v.ats == 0).sum()),
                pf=round(v.pf.mean(), 1), pa=round(v.pa.mean(), 1),
                tom=round((v['tk'].fillna(0) - v.give.fillna(0)).sum() / n, 2),
                tot_tom=int((v['tk'].fillna(0) - v.give.fillna(0)).sum()),
                sacks=round(v.sacks.fillna(0).mean(), 1), sacked=round(v.sacked.fillna(0).mean(), 1))
        if team in pr.index:
            row['press'] = {k: round(float(pr.loc[team, k]), 3) for k in pr.columns}
        res[team] = row
    return res


def _pressure(adv_pass):
    a = adv_pass[adv_pass.game_type == 'REG'].copy()
    a['db'] = np.where(a.times_pressured_pct > 0, a.times_pressured / a.times_pressured_pct, np.nan)
    off = a.groupby('team').agg(pr=('times_pressured', 'sum'), bl=('times_blitzed', 'sum'), db=('db', 'sum'))
    de = a.groupby('opponent').agg(pr=('times_pressured', 'sum'), bl=('times_blitzed', 'sum'), db=('db', 'sum'))
    out = pd.DataFrame({'off_press': off.pr / off.db, 'off_blitzed': off.bl / off.db,
                        'def_press': de.pr / de.db, 'def_blitz': de.bl / de.db}).dropna()
    return out


def add_pressure_ranks(rank, adv_pass):
    """Adds pressure rates to the Matchup tab's rank table (1 = best)."""
    pr = _pressure(adv_pass)
    if pr.empty:
        return rank
    r_off = pr.off_press.rank(method='min').astype(int)                  # less pressure allowed = better
    r_def = pr.def_press.rank(method='min', ascending=False).astype(int)  # more pressure generated = better
    r_bl = pr.def_blitz.rank(method='min', ascending=False).astype(int)
    for t in rank:
        if t in pr.index:
            rank[t]['Off Pressure Allowed %'] = [round(float(pr.loc[t, 'off_press']), 3), int(r_off[t])]
            rank[t]['Def Pressure %'] = [round(float(pr.loc[t, 'def_press']), 3), int(r_def[t])]
            rank[t]['Def Blitz %'] = [round(float(pr.loc[t, 'def_blitz']), 3), int(r_bl[t])]
    return rank


def key_number_rates(games):
    """How often games land exactly on 3 or 7 when the line is within a point of it (2010+)."""
    g = games[(games.game_type == 'REG') & games.result.notna() & (games.season >= 2010)]
    out = {}
    for k in (3, 7):
        near = g[(g.spread_line.abs() >= k - 1) & (g.spread_line.abs() <= k + 1)]
        out[k] = round(float((near.result.abs() == k).mean()), 3)
    return out


def flags_for_week(games, pbp, season, week, slate):
    """Per-game list of situations that apply, each with its historical record."""
    t = _team_rows(games, season)
    hist = t[(t.week < week) & t.pf.notna()].copy()
    to = _turnovers_sacks(pbp)
    hist = hist.merge(to[['game_id', 'team', 'give']], on=['game_id', 'team'], how='left')
    hist = hist.merge(to[['game_id', 'team', 'give']].rename(columns={'team': 'opp', 'give': 'tk'}), on=['game_id', 'opp'], how='left')
    knr = key_number_rates(games)
    cur = t[t.week == week].set_index('team')
    out = {}
    for g in slate:
        items = []
        T = g.get('mline')                       # home line (negative = home favored)
        for team, home in ((g['a'], False), (g['h'], True)):
            if team not in cur.index:
                continue
            c = cur.loc[team]
            line = None if T is None else (-T if home else T)   # expected margin for this team
            fav, dog = line is not None and line > 0, line is not None and line < 0
            h = hist[hist.team == team].sort_values('week')
            last = h.iloc[-1] if len(h) else None
            gp = len(h)
            keys = []
            if c.rest <= 6 and c.orest >= 9: keys.append('short_rest')
            if c.rest >= 13: keys.append('off_bye')
            if c.orest >= 13: keys.append('opp_off_bye')
            if last is not None and last.margin >= 17:
                keys.append('road_fav_big_win' if (fav and not home) else ('fav_big_win' if fav else None))
            if last is not None and last.margin <= -17 and dog: keys.append('dog_big_loss')
            if c['div'] == 1 and dog: keys.append('div_dog')
            if home and dog: keys.append('home_dog')
            if home and line is not None and line >= 10: keys.append('home_fav_10')
            if not home and line is not None and line <= -7: keys.append('road_dog_7')
            if not home and team in WEST and c.opp in EAST and str(c.gametime) < '13:30': keys.append('west_early')
            if last is not None and fav and last.margin - last.line <= -10: keys.append('fav_failed')
            if gp >= 6:
                wp = ((h.margin > 0).sum() + 0.5 * (h.margin == 0).sum()) / gp
                exp = 0.5 + h.margin.sum() / gp * 0.028
                if wp - exp >= 0.15: keys.append('lucky')
                if wp - exp <= -0.15: keys.append('unlucky')
                tom = (h['tk'].fillna(0) - h.give.fillna(0)).sum() / gp
                if tom >= 0.75: keys.append('to_plus')
                if tom <= -0.75: keys.append('to_minus')
            for k in keys:
                if not k:
                    continue
                lab, cv, n, a, b, halves = STATS[k]
                items.append(dict(team=team, key=k, text=lab, cover=cv, n=n, a=a, b=b, halves=halves, verdict=verdict(cv, a, b)))
        if T is not None:
            for k in (3, 7):
                if abs(abs(T) - k) <= 0.5:
                    items.append(dict(team='', key=f'key{k}', text=f'Line is on or next to {k}', info=True,
                                      detail=f'When the line is near {k}, {round(knr[k] * 100)}% of games end exactly on {k}. A half point here matters: shop for the best number.'))
        out[g['id']] = items
    return out
