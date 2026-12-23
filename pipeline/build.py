"""Full refresh: download nflverse data, refit, project the current week, publish to Supabase, then lock and grade.

Usage: python build.py [--dry-run] [--skip-download]
"""
import json, os, subprocess, sys, datetime as dt
from common import DATA, NFLVERSE, GAMES_CSV, download, get_json, current_season, now_et, ingest, app_data
import picks, grading, odds, situations
import pandas as pd
from teams import TEAMS

DRY = '--dry-run' in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, NFL_DATA=DATA)


def step(*args):
    print('>', ' '.join(args), flush=True)
    subprocess.run([sys.executable, *args], cwd=HERE, env=ENV, check=True, stdout=sys.stdout, stderr=sys.stderr)


def fetch_data(season):
    for y in range(2018, season + 1):
        p = f'{DATA}/pbp_{y}.parquet'
        if y == season or not os.path.exists(p) or os.path.getsize(p) < 1000:
            download(f'{NFLVERSE}/pbp/play_by_play_{y}.parquet', p)
    download(GAMES_CSV, f'{DATA}/games.csv')
    download(f'{NFLVERSE}/injuries/injuries_{season}.csv', f'{DATA}/inj_{season}.csv')
    download(f'{NFLVERSE}/snap_counts/snap_counts_{season}.csv', f'{DATA}/snaps_{season}.csv')
    try:
        download(f'{NFLVERSE}/pfr_advstats/advstats_week_pass_{season}.csv', f'{DATA}/adv_pass_{season}.csv')
    except RuntimeError as e:
        print('pressure stats unavailable', e)


def weather_for(games):
    """Open-Meteo hourly forecast at kickoff for outdoor games."""
    out = {}
    for g in games:
        if g['roof'] not in ('outdoors', 'open'):
            continue
        d, t = g['kickoff'].split(' ')
        hh = t[:2] + ':00'
        url = (f"https://api.open-meteo.com/v1/forecast?latitude={g['lat']:.4f}&longitude={g['lon']:.4f}"
               f"&hourly=temperature_2m,wind_speed_10m&temperature_unit=fahrenheit&wind_speed_unit=mph"
               f"&timezone=America%2FNew_York&start_hour={d}T{hh}&end_hour={d}T{hh}")
        try:
            h = get_json(url)['hourly']
            out[g['game_id']] = {'temp': h['temperature_2m'][0], 'wind': h['wind_speed_10m'][0]}
        except Exception as e:  # noqa: BLE001  (forecast too far out or API down: neutral weather)
            print('weather unavailable for', g['game_id'], e)
    return out


def research_blobs():
    P = json.load(open(f'{DATA}/research_payload.json'))
    rk, log, h2h = P[0]['values'], P[1]['values'], P[2]['values']
    hdr = rk[0]
    want = ['Off Points/G', 'Off Pass Yds/G', 'Off Rush Yds/G', 'Off EPA/Play', 'Off 3rd Down %', 'Off Red Zone TD %', 'Off Turnovers/G',
            'Off Sacks Allowed/G', 'Def Points Allowed/G', 'Def Pass Yds Allowed/G', 'Def Rush Yds Allowed/G', 'Def EPA/Play Allowed',
            'Def 3rd Down % Allowed', 'Def Red Zone TD % Allowed', 'Def Takeaways/G', 'Def Sacks/G']
    rank = {}
    for r in rk[1:]:
        if r and r[0]:
            rank[r[0]] = {'name': r[1], 'gp': r[2], **{w: [r[hdr.index(w)], r[hdr.index(w + ' Rk')]] for w in want}}
    logs = {}
    lh = log[0]
    for r in log[1:]:
        if r and r[0]:
            d = dict(zip(lh, r))
            logs.setdefault(d['Team'], []).append([d['Wk'], str(d['Date'])[5:], d['Opponent'], d['Result'], str(d['Score']).lstrip("'"),
                                                   d['Total Yds'], d['Opp Total Yds'], d['Spread'], d['ATS'], d['Total'], d['O/U']])
    h = {}
    hh = h2h[0]
    for r in h2h[1:]:
        if r and r[0]:
            d = dict(zip(hh, r))
            h.setdefault(d['Key'], []).append([d['Season'], d['Wk'], d['Score'], d['Winner'], d['ATS winner'], d['O/U']])
    return rank, logs, h


def main():
    season = current_season()
    if '--skip-download' not in sys.argv:
        fetch_data(season)
    step('features.py')
    step('fit.py')
    try:
        step('run_week.py', str(season))
    except subprocess.CalledProcessError:
        print('No unplayed games left this season: nothing to project.')
        return
    wk = json.load(open(f'{DATA}/week.json'))
    week = wk['week']
    step('research.py', str(season), str(week))
    wx = weather_for(wk['games'])
    events, credits = odds.fetch()
    parsed = odds.parse(events)
    swapped = odds.apply_to_week(wk, parsed)
    print(f'odds: {len(parsed)} games priced, {swapped} using live consensus, credits left {credits}')
    slate = picks.build(wk, wx)
    for g in slate:
        g['an'], g['hn'] = TEAMS[g['a']][0], TEAMS[g['h']][0]
    rank, logs, h2h = research_blobs()
    now = now_et()
    prev = []
    if not DRY:
        try:
            prev = app_data().get('slate') or []
        except Exception as e:  # noqa: BLE001
            print('could not read previous slate', e)
    odds.attach(slate, parsed, prev, now.isoformat())
    # home/away splits, pressure ranks and the situation check
    splits = {}
    try:
        games = pd.read_csv(f'{DATA}/games.csv', low_memory=False)
        pbp = pd.read_parquet(f'{DATA}/pbp_{season}.parquet', columns=['game_id', 'posteam', 'season_type', 'interception', 'fumble_lost', 'sack'])
        ap = f'{DATA}/adv_pass_{season}.csv'
        adv = pd.read_csv(ap) if os.path.exists(ap) else pd.DataFrame(columns=['game_type', 'team', 'opponent', 'times_pressured', 'times_pressured_pct', 'times_blitzed'])
        splits = situations.splits(games, pbp, adv, season)
        rank = situations.add_pressure_ranks(rank, adv)
        fl = situations.flags_for_week(games, pbp, season, week, slate)
        for g in slate:
            g['flags'] = fl.get(g['id'], [])
        print('situations:', sum(len(v) for v in fl.values()), 'notes;', len(splits), 'team splits')
    except Exception as e:  # noqa: BLE001  (never block the slate on the extras)
        print('situations failed', repr(e))
    meta = dict(season=season, week=week, updated_at=now.isoformat(), updated_text=now.strftime('%a %-m/%-d %-I:%M %p ET'),
                games=len(slate), total_bias=round(-wk.get('total_bias', 0.0), 2), settings=picks.S,
                injuries=wk['injuries'], qbs=wk['qbs'][:64],
                odds=dict(ok=events is not None, games=len(parsed), live=swapped, credits=credits, ts=now.isoformat()))
    os.makedirs(f'{DATA}/out', exist_ok=True)
    for k, v in dict(meta=meta, slate=slate, rank=rank, log=logs, h2h=h2h, splits=splits).items():
        json.dump(v, open(f'{DATA}/out/{k}.json', 'w'), default=str)
    print(f'week {week}: {len(slate)} games, top picks: {[g["top"] for g in slate if g["top"]]}')
    if DRY:
        print('dry run: nothing published')
        return
    for k, v in dict(slate=slate, rank=rank, log=logs, h2h=h2h, splits=splits, meta=meta).items():
        print('publish', k, ingest('kv', {'key': k, 'value': v}))
    seed = os.path.join(HERE, 'seed', 'results_wk12_13.json')
    print('seed results', ingest('results', json.load(open(seed))))
    # lock and grade in the same run
    import gameday
    gameday.run(fetch_games=False)


if __name__ == '__main__':
    main()
