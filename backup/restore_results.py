"""Reload the logged pick history (backup/results.csv) into Supabase through nfl_ingest.

    cd pipeline
    NFL_INGEST_TOKEN=... python ../backup/restore_results.py

Uses the Supabase project in pipeline/common.py (for a new project set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY).
Safe to run twice: existing rows are kept and only empty fields get filled.
"""
import csv, datetime as dt, os, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
from common import ingest  # noqa: E402

ET = ZoneInfo('America/New_York')
INT = {'ml_price', 'away_pts', 'home_pts', 'close_aml', 'close_hml'}
NUM = {'ml_score', 'spread_score', 'ou_score', 'close_sp', 'close_tot'}

rows = []
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results.csv')) as f:
    for r in csv.DictReader(f):
        out = {k: (None if v == '' else int(v) if k in INT else float(v) if k in NUM else v) for k, v in r.items()}
        season, week = r['game_id'].split('_')[:2]
        k = dt.datetime.fromisoformat(r['kickoff_ts'].replace('Z', '+00:00')).astimezone(ET)
        out.update(season=int(season), week=int(week), kickoff=k.strftime('%a %-m/%-d %-I:%M %p'))
        if out['away_pts'] is not None:
            out['graded_at'] = r['kickoff_ts']
        rows.append(out)

print(f'restoring {len(rows)} games ->', ingest('results', rows))
