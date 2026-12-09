"""Build team-game efficiency table from nflverse play-by-play, and opponent-adjusted
recency-weighted ratings snapshots for any (season, week)."""
import numpy as np, pandas as pd, sys
from teams import ALIAS

import os
DATA = os.environ.get('NFL_DATA', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data'))
import glob, re
SEASONS = sorted(int(re.findall(r'(\d{4})', p)[-1]) for p in glob.glob(f'{DATA}/pbp_*.parquet'))

def fix(s):
    return s.replace(ALIAS)

def load_pbp():
    cols = ['game_id','season','week','season_type','game_date','posteam','defteam','home_team','away_team',
            'play_type','epa','qb_epa','success','pass','rush','qb_dropback','sack','wp','yards_gained','down',
            'passer_player_id','passer_player_name','fumble','fumble_lost','interception','special','fixed_drive',
            'cpoe','qb_hit','posteam_score_post','defteam_score_post','qtr','score_differential']
    out = []
    for y in SEASONS:
        p = pd.read_parquet(f'{DATA}/pbp_{y}.parquet', columns=cols)
        out.append(p)
    p = pd.concat(out, ignore_index=True)
    for c in ['posteam','defteam','home_team','away_team']:
        p[c] = fix(p[c])
    return p

def team_games(p):
    """One row per team per game with offensive efficiency (defense = opponent's offense row)."""
    p = p[p.season_type.isin(['REG','POST'])]
    plays = p[(p['pass'] == 1) | (p['rush'] == 1)]
    plays = plays[plays.epa.notna() & plays.posteam.notna() & (plays.special != 1)].copy()
    # luck regression: half of fumble EPA is recovery luck
    plays['epa_adj'] = np.where(plays.fumble == 1, plays.epa * 0.5, plays.epa)
    allplays = plays
    neut = plays[(plays.wp >= 0.1) & (plays.wp <= 0.9)]   # garbage-time filter
    neut = neut.assign(explosive=((neut['pass'] == 1) & (neut.yards_gained >= 20)) | ((neut['rush'] == 1) & (neut.yards_gained >= 12)),
                       early=neut.down.isin([1, 2]))
    g = neut.groupby(['game_id','season','week','posteam','defteam'])
    tg = pd.DataFrame({
        'plays': g.size(),
        'epa': g.epa_adj.mean(),
        'sr': g.success.mean(),
        'pass_n': g['pass'].sum(),
        'pass_epa': g.apply(lambda d: d.loc[d['pass'] == 1, 'epa_adj'].mean(), include_groups=False),
        'rush_epa': g.apply(lambda d: d.loc[d['rush'] == 1, 'epa_adj'].mean(), include_groups=False),
        'early_epa': g.apply(lambda d: d.loc[d.early, 'epa_adj'].mean(), include_groups=False),
        'expl': g.explosive.mean(),
        'sack_rate': g.apply(lambda d: d.loc[d.qb_dropback == 1, 'sack'].mean(), include_groups=False),
    }).reset_index()
    tg['pass_rate'] = tg.pass_n / tg.plays
    # pace + drives from all plays
    ga = allplays.groupby(['game_id','posteam'])
    pace = pd.DataFrame({'all_plays': ga.size(), 'drives': ga.fixed_drive.nunique()}).reset_index()
    tg = tg.merge(pace, on=['game_id','posteam'], how='left')
    return tg

def qb_table(p):
    """Per QB per game dropback EPA (neutral situations)."""
    d = p[(p.qb_dropback == 1) & p.qb_epa.notna() & p.passer_player_id.notna() & (p.wp >= 0.1) & (p.wp <= 0.9)]
    d = d[d.season_type.isin(['REG','POST'])].copy()
    d['qb_epa_adj'] = np.where(d.fumble == 1, d.qb_epa * 0.5, d.qb_epa)
    g = d.groupby(['game_id','season','week','posteam','passer_player_id'])
    q = pd.DataFrame({'db': g.size(), 'qepa': g.qb_epa_adj.mean(), 'name': g.passer_player_name.last()}).reset_index()
    return q

if __name__ == '__main__':
    p = load_pbp()
    tg = team_games(p); tg.to_parquet(f'{DATA}/team_games.parquet')
    q = qb_table(p); q.to_parquet(f'{DATA}/qb_games.parquet')
    print(tg.shape, q.shape); print(tg.describe().T[['mean','std']])
