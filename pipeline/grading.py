"""Lock picks before kickoff and grade them after the final."""
import datetime as dt
import pandas as pd
from common import ET


def kickoff_ts(kickoff):
    """'YYYY-MM-DD HH:MM' Eastern -> aware datetime."""
    return dt.datetime.strptime(kickoff, '%Y-%m-%d %H:%M').replace(tzinfo=ET)


def lock_row(g, season, week):
    return dict(game_id=g['id'], season=season, week=week, game=f"{g['a']} @ {g['h']}", kickoff=g['k'],
                kickoff_ts=kickoff_ts(g['kickoff']).isoformat(), ml=g['ml'] or None, ml_price=g['mlp'], ml_score=g['mls'],
                spread=g['sp'] or None, spread_score=g['sps'], ou=g['ou'] or None, ou_score=g['ous'], top=g['top'] or None)


def _res(x):
    return 'W' if x > 0 else ('L' if x < 0 else 'P')


def grade_row(r, ap, hp):
    a, h = r['game'].split(' @ ')
    out = dict(game_id=r['game_id'], season=r['season'], week=r['week'], game=r['game'], away_pts=int(ap), home_pts=int(hp),
               graded_at=dt.datetime.now(dt.timezone.utc).isoformat())
    if r.get('ml'):
        out['ml_res'] = 'P' if ap == hp else ('W' if (r['ml'] == h) == (hp > ap) else 'L')
    if r.get('spread'):
        team, line = r['spread'].rsplit(' ', 1)
        ln = 0.0 if line == 'PK' else float(line)
        out['spread_res'] = _res((hp - ap if team == h else ap - hp) + ln)
    if r.get('ou'):
        side, line = r['ou'].split(' ')
        out['ou_res'] = _res((ap + hp - float(line)) * (1 if side == 'Over' else -1))
    top = r.get('top')
    if top:
        out['top_res'] = out.get('ml_res') if top.endswith(' ML') else (out.get('spread_res') if top == r.get('spread') else out.get('ou_res'))
    return out


def to_lock(slate, results, now, season, week, before_min=150, after_min=20):
    have = {r['game_id'] for r in results}
    rows = []
    for g in slate:
        if g['id'] in have:
            continue
        k = kickoff_ts(g['kickoff'])
        if k - dt.timedelta(minutes=before_min) <= now <= k + dt.timedelta(minutes=after_min):
            rows.append(lock_row(g, season, week))
    return rows


def to_grade(results, games_csv_path, now):
    g = pd.read_csv(games_csv_path).set_index('game_id')
    rows = []
    for r in results:
        if r.get('away_pts') is not None:
            continue
        ts = pd.Timestamp(r['kickoff_ts'])
        if now < ts + pd.Timedelta(hours=3) or r['game_id'] not in g.index:
            continue
        x = g.loc[r['game_id']]
        if pd.isna(x.away_score) or pd.isna(x.home_score):
            continue
        rows.append(grade_row(r, int(x.away_score), int(x.home_score)))
    return rows
