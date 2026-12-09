"""Runs every 30 minutes: lock picks shortly before kickoff, grade finished games."""
import datetime as dt, sys
from common import DATA, GAMES_CSV, download, app_data, ingest, now_et
import grading, odds


def run(fetch_games=True):
    d = app_data()
    meta, slate, results = d.get('meta') or {}, d.get('slate') or [], d.get('results') or []
    now = now_et()
    locks = grading.to_lock(slate, results, now, meta.get('season'), meta.get('week'))
    if locks:
        print('lock', [r['game'] for r in locks], ingest('results', locks))
    results = results + locks
    utc = dt.datetime.now(dt.timezone.utc)
    if odds.due_for_close(results, utc):
        events, credits = odds.fetch()
        closes = odds.closing_rows(results, odds.parse(events), utc)
        if closes:
            print('closing lines', [r['game'] for r in closes], ingest('results', closes), 'credits left', credits)
    if any(r.get('away_pts') is None for r in results):
        if fetch_games:
            download(GAMES_CSV, f'{DATA}/games.csv')
        grades = grading.to_grade(results, f'{DATA}/games.csv', now)
        if grades:
            print('grade', [(r['game'], r['away_pts'], r['home_pts']) for r in grades], ingest('results', grades))
    if not locks:
        print('nothing to lock at', now.strftime('%a %H:%M ET'))


if __name__ == '__main__':
    run()
