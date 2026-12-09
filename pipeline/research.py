"""Research data: team rankings (current season), last-10 game logs, H2H for the current slate.
Writes DATA/research_payload.json as [{range, values}] for the Rankings, GameLog and H2H tabs."""
import json, sys, numpy as np, pandas as pd
from teams import TEAMS, ALIAS
import os
DATA = os.environ.get('NFL_DATA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data'))

def team_box(season):
    p = pd.read_parquet(f'{DATA}/pbp_{season}.parquet', columns=[
        'game_id', 'season_type', 'posteam', 'defteam', 'pass', 'rush', 'play_type', 'passing_yards', 'rushing_yards',
        'receiving_yards', 'yards_gained', 'sack', 'pass_touchdown', 'rush_touchdown', 'interception', 'fumble_lost',
        'third_down_converted', 'third_down_failed', 'epa', 'fixed_drive', 'yardline_100', 'fixed_drive_result', 'special'])
    for c in ['posteam', 'defteam']:
        p[c] = p[c].replace(ALIAS)
    p = p[p.posteam.notna() & p.season_type.isin(['REG', 'POST'])]
    pl = p[((p['pass'] == 1) | (p['rush'] == 1)) & (p.special != 1)]
    g = p.groupby(['game_id', 'posteam'])
    out = pd.DataFrame({
        'pass_yds': g.passing_yards.sum() + p[p.sack == 1].groupby(['game_id', 'posteam']).yards_gained.sum().reindex(g.size().index).fillna(0),
        'rush_yds': g.rushing_yards.sum(), 'rec_yds': g.receiving_yards.sum(),
        'pass_td': g.pass_touchdown.sum(), 'rush_td': g.rush_touchdown.sum(),
        'to': g.interception.sum() + g.fumble_lost.sum(), 'sacks_allowed': g.sack.sum(),
        'third_conv': g.third_down_converted.sum(), 'third_att': g.third_down_converted.sum() + g.third_down_failed.sum(),
    })
    gp = pl.groupby(['game_id', 'posteam'])
    out['plays'] = gp.size(); out['epa_sum'] = gp.epa.sum()
    d = p[p.fixed_drive.notna()].groupby(['game_id', 'posteam', 'fixed_drive']).agg(minyl=('yardline_100', 'min'), res=('fixed_drive_result', 'last'))
    d = d[d.minyl <= 20]
    rz = d.groupby(['game_id', 'posteam']).agg(rz_trips=('res', 'size'), rz_td=('res', lambda s: (s == 'Touchdown').sum()))
    out = out.join(rz).fillna({'rz_trips': 0, 'rz_td': 0}).reset_index()
    out['tot_yds'] = out.pass_yds + out.rush_yds
    return out

def build(season, week):
    games = pd.read_csv(f'{DATA}/games.csv')
    for c in ['away_team', 'home_team']:
        games[c] = games[c].replace(ALIAS)
    seasons = [season - 3, season - 2, season - 1, season]
    box = pd.concat([team_box(s) for s in seasons if __import__('os').path.exists(f'{DATA}/pbp_{s}.parquet')])
    g = games[games.season.isin(seasons) & games.result.notna()]
    rows = []
    for _, x in g.iterrows():
        for side, opp in (('home', 'away'), ('away', 'home')):
            t, o = x[f'{side}_team'], x[f'{opp}_team']
            pf, pa = x[f'{side}_score'], x[f'{opp}_score']
            line = -x.spread_line if side == 'home' else x.spread_line  # team's spread
            rows.append(dict(game_id=x.game_id, season=x.season, week=x.week, gameday=x.gameday, gtype=x.game_type, team=t, opp=o,
                             ha='vs' if side == 'home' else '@', pf=pf, pa=pa, line=line, total_line=x.total_line))
    tg = pd.DataFrame(rows)
    b = box.rename(columns={'posteam': 'team'})
    tg = tg.merge(b, on=['game_id', 'team'], how='left')
    ob = box.rename(columns={'posteam': 'opp'}).add_prefix('o_').rename(columns={'o_game_id': 'game_id', 'o_opp': 'opp'})
    tg = tg.merge(ob, on=['game_id', 'opp'], how='left')

    # ---------- Rankings (current season, regular season) ----------
    cur = tg[(tg.season == season) & (tg.gtype == 'REG')]
    agg = cur.groupby('team')
    gp = agg.size()
    S = lambda c: agg[c].sum()
    R = pd.DataFrame(index=sorted(TEAMS))
    R['GP'] = gp
    def pg(c): return S(c) / gp
    stats = [  # name, series, higher_is_better
        ('Off Points/G', pg('pf'), True), ('Off Total Yds/G', pg('tot_yds'), True), ('Off Pass Yds/G', pg('pass_yds'), True),
        ('Off Rush Yds/G', pg('rush_yds'), True), ('Off Rec Yds/G', pg('rec_yds'), True), ('Off Pass TD/G', pg('pass_td'), True),
        ('Off Rush TD/G', pg('rush_td'), True), ('Off Rec TD/G', pg('pass_td'), True), ('Off Yds/Play', S('tot_yds') / S('plays'), True),
        ('Off EPA/Play', S('epa_sum') / S('plays'), True), ('Off 3rd Down %', S('third_conv') / S('third_att'), True),
        ('Off Red Zone TD %', S('rz_td') / S('rz_trips'), True), ('Off Turnovers/G', pg('to'), False), ('Off Sacks Allowed/G', pg('sacks_allowed'), False),
        ('Def Points Allowed/G', pg('pa'), False), ('Def Total Yds Allowed/G', pg('o_tot_yds'), False), ('Def Pass Yds Allowed/G', pg('o_pass_yds'), False),
        ('Def Rush Yds Allowed/G', pg('o_rush_yds'), False), ('Def Rec Yds Allowed/G', pg('o_rec_yds'), False), ('Def Pass TD Allowed/G', pg('o_pass_td'), False),
        ('Def Rush TD Allowed/G', pg('o_rush_td'), False), ('Def Rec TD Allowed/G', pg('o_pass_td'), False), ('Def Yds/Play Allowed', S('o_tot_yds') / S('o_plays'), False),
        ('Def EPA/Play Allowed', S('o_epa_sum') / S('o_plays'), False), ('Def 3rd Down % Allowed', S('o_third_conv') / S('o_third_att'), False),
        ('Def Red Zone TD % Allowed', S('o_rz_td') / S('o_rz_trips'), False), ('Def Takeaways/G', pg('o_to'), True), ('Def Sacks/G', pg('o_sacks_allowed'), True),
    ]
    hdr = ['Team', 'Name', 'GP']
    for name, s, hib in stats:
        R[name] = s
        R[name + ' Rk'] = s.rank(ascending=not hib, method='min')
        hdr += [name, name + ' Rk']
    R['Name'] = [TEAMS[t][0] for t in R.index]
    def fmt(name, v):
        if pd.isna(v): return ''
        if name.endswith(' Rk') or name == 'GP': return int(v)
        if '%' in name: return round(float(v), 3)
        if 'EPA' in name: return round(float(v), 3)
        if 'TD' in name or 'Turnovers' in name or 'Sacks' in name or 'Takeaways' in name or 'Yds/Play' in name: return round(float(v), 2)
        return round(float(v), 1)
    rank_rows = [hdr] + [[t, R.loc[t, 'Name']] + [fmt(h, R.loc[t, h]) for h in hdr[2:]] for t in R.index]

    # ---------- Last 10 games per team ----------
    tg = tg.sort_values(['gameday', 'game_id'])
    def ats(r):
        if pd.isna(r.line): return ''
        m = r.pf - r.pa + r.line
        return 'W' if m > 0 else ('L' if m < 0 else 'P')
    def ou(r):
        if pd.isna(r.total_line): return ''
        t = r.pf + r.pa
        return 'O' if t > r.total_line else ('U' if t < r.total_line else 'P')
    log = [['Team', 'N', 'Season', 'Wk', 'Date', 'Opponent', 'Result', 'Score', 'Pass Yds', 'Rush Yds', 'Total Yds', 'Opp Pass Yds',
            'Opp Rush Yds', 'Opp Total Yds', 'TO', 'Spread', 'ATS', 'Total', 'O/U']]
    for t in sorted(TEAMS):
        last = tg[tg.team == t].tail(10).iloc[::-1]
        for i, (_, r) in enumerate(last.iterrows(), 1):
            res = 'W' if r.pf > r.pa else ('L' if r.pf < r.pa else 'T')
            wk = int(r.week) if r.gtype == 'REG' else r.gtype
            num = lambda v: '' if pd.isna(v) else int(round(v))
            log.append([t, i, int(r.season), wk, r.gameday, f"{r.ha} {r.opp}", res, "'" + f"{int(r.pf)}-{int(r.pa)}",
                        num(r.pass_yds), num(r.rush_yds), num(r.tot_yds), num(r.o_pass_yds), num(r.o_rush_yds), num(r.o_tot_yds),
                        num(r.to), '' if pd.isna(r.line) else float(r.line), ats(r),
                        '' if pd.isna(r.total_line) else float(r.total_line), ou(r)])

    # ---------- H2H for this week's slate, last 3 seasons ----------
    slate = games[(games.season == season) & (games.week == week)]
    h2h = [['Key', 'Season', 'Wk', 'Date', 'Away', 'Home', 'Score', 'Winner', 'Margin', 'Total pts', 'Home spread', 'ATS winner', 'Total line', 'O/U']]
    hg = g[g.season >= season - 2].sort_values('gameday', ascending=False)
    for _, s in slate.iterrows():
        a, h = s.away_team, s.home_team
        key = f"{a} @ {h}"
        m = hg[((hg.away_team == a) & (hg.home_team == h)) | ((hg.away_team == h) & (hg.home_team == a))]
        for _, r in m.iterrows():
            hs, as_ = int(r.home_score), int(r.away_score)
            win = r.home_team if hs > as_ else (r.away_team if as_ > hs else 'Tie')
            hl = -r.spread_line
            atsw = '' if pd.isna(hl) else (r.home_team if hs - as_ + hl > 0 else (r.away_team if hs - as_ + hl < 0 else 'Push'))
            tot = hs + as_
            o = '' if pd.isna(r.total_line) else ('Over' if tot > r.total_line else ('Under' if tot < r.total_line else 'Push'))
            wk = int(r.week) if r.game_type == 'REG' else r.game_type
            h2h.append([key, int(r.season), wk, r.gameday, r.away_team, r.home_team, f"{r.away_team} {as_} - {r.home_team} {hs}",
                        win, abs(hs - as_), tot, '' if pd.isna(hl) else float(hl), atsw,
                        '' if pd.isna(r.total_line) else float(r.total_line), o])
    return rank_rows, log, h2h

def col(n):
    s = ''
    while n:
        n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s

def pad(rows, n, w):
    rows = [r + [''] * (w - len(r)) for r in rows]
    return rows + [[''] * w for _ in range(n - len(rows))]

if __name__ == '__main__':
    season = int(sys.argv[1])
    week = int(sys.argv[2]) if len(sys.argv) > 2 else json.load(open(f'{DATA}/week.json'))['week']
    rk, log, h2h = build(season, week)
    P = [{'range': f'Rankings!A1:{col(len(rk[0]))}33', 'values': rk},
         {'range': f'GameLog!A1:S330', 'values': pad(log, 330, 19)},
         {'range': f'H2H!A1:N200', 'values': pad(h2h, 200, 14)}]
    json.dump(P, open(f'{DATA}/research_payload.json', 'w'), default=str)
    print(len(rk[0]), 'rank cols;', len(log) - 1, 'log rows;', len(h2h) - 1, 'h2h rows')
