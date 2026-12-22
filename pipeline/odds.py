"""The Odds API: prices from each US sportsbook, consensus lines, line movement and closing lines.

One call (h2h + spreads + totals, US books) costs 3 credits. The daily build makes one call and the
closing-line capture makes one call per kickoff window, about 150 credits a month in season.
"""
import datetime as dt, json, os, statistics, urllib.request, urllib.error
from teams import TEAMS

ENV_KEY = os.environ.get('ODDS_API_KEY', '').strip().strip('`"\'').strip()


def api_key():
    """The key saved from the app's Model tab wins; the GitHub secret is the fallback."""
    try:
        from common import rpc, TOKEN
        if TOKEN:
            k = (rpc('nfl_get_secret', {'p_token': TOKEN, 'p_name': 'odds_api_key'}) or '').strip()
            if k:
                return k, 'app'
    except Exception as e:  # noqa: BLE001
        print('odds: could not read the key saved in the app', e)
    return ENV_KEY, 'github'
URL = ('https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds'
       '?apiKey={k}&regions=us&markets=h2h,spreads,totals&oddsFormat=american&dateFormat=iso')
BY_NAME = {v[0]: k for k, v in TEAMS.items()}
MIN_BOOKS = 3          # need at least this many books before the consensus replaces the nflverse line


def be(o):
    return -o / (100 - o) if o < 0 else 100 / (o + 100)


def to_american(p):
    return int(round(-100 * p / (1 - p))) if p >= 0.5 else int(round(100 * (1 - p) / p))


def half(x):
    return round(x * 2) / 2


def fetch():
    """Returns (events, credits_remaining) or (None, None) when no key or the API is down."""
    key, src = api_key()
    if not key:
        print('odds: no Odds API key set, using nflverse lines')
        return None, None
    print(f'odds: using key ending {key[-4:]} from {src}')
    try:
        req = urllib.request.Request(URL.format(k=key), headers={'User-Agent': 'nfl-model'})
        with urllib.request.urlopen(req, timeout=30) as r:
            left = r.headers.get('x-requests-remaining')
            return json.loads(r.read()), left
    except urllib.error.HTTPError as e:
        print('odds: API error', e.code, e.read().decode()[:200])
    except Exception as e:  # noqa: BLE001
        print('odds: unavailable', e)
    return None, None


def parse(events):
    """{(away, home, 'YYYY-MM-DD'): {'books': [...], 'cons': {...}}} keyed by team abbreviations."""
    out = {}
    for ev in events or []:
        a, h = BY_NAME.get(ev['away_team']), BY_NAME.get(ev['home_team'])
        if not a or not h:
            continue
        books = []
        for bk in ev.get('bookmakers', []):
            row = {'b': bk['title']}
            for m in bk.get('markets', []):
                oc = {o['name']: o for o in m['outcomes']}
                if m['key'] == 'h2h' and ev['home_team'] in oc and ev['away_team'] in oc:
                    row['aml'], row['hml'] = oc[ev['away_team']]['price'], oc[ev['home_team']]['price']
                elif m['key'] == 'spreads' and ev['home_team'] in oc and ev['away_team'] in oc:
                    row['sp'] = oc[ev['home_team']]['point']
                    row['sph'], row['spa'] = oc[ev['home_team']]['price'], oc[ev['away_team']]['price']
                elif m['key'] == 'totals' and 'Over' in oc and 'Under' in oc:
                    row['tot'], row['op'], row['up'] = oc['Over']['point'], oc['Over']['price'], oc['Under']['price']
            if len(row) > 1:
                books.append(row)
        if not books:
            continue
        kick = dt.datetime.fromisoformat(ev['commence_time'].replace('Z', '+00:00'))
        out[(a, h)] = {'books': books, 'cons': consensus(books), 'commence': kick.isoformat()}
    return out


def consensus(books):
    c = {'n': len(books)}
    sp = [b['sp'] for b in books if 'sp' in b]
    tot = [b['tot'] for b in books if 'tot' in b]
    ml = [(b['aml'], b['hml']) for b in books if 'aml' in b]
    if sp:
        c['sp'] = half(statistics.median(sp))
    if tot:
        c['tot'] = half(statistics.median(tot))
    if ml:
        c['aml'] = to_american(statistics.median(be(x[0]) for x in ml))
        c['hml'] = to_american(statistics.median(be(x[1]) for x in ml))
        c['best_aml'] = max(books, key=lambda b: b.get('aml', -99999))
        c['best_hml'] = max(books, key=lambda b: b.get('hml', -99999))
        c['best_aml'] = {'b': c['best_aml']['b'], 'o': c['best_aml']['aml']}
        c['best_hml'] = {'b': c['best_hml']['b'], 'o': c['best_hml']['hml']}
    return c


def apply_to_week(week_json, parsed):
    """Swap the nflverse market lines for the live consensus where enough books post a line."""
    n = 0
    for g in week_json['games']:
        o = parsed.get((g['away'], g['home']))
        if not o or o['cons']['n'] < MIN_BOOKS:
            continue
        c = o['cons']
        if 'sp' in c:
            g['home_line'] = c['sp']
        if 'tot' in c:
            g['total_line'] = c['tot']
        if 'aml' in c:
            g['away_ml'], g['home_ml'] = c['aml'], c['hml']
        n += 1
    return n


def attach(slate, parsed, prev_slate, stamp):
    """Put per-book prices, consensus and the opening line (first one we saw) on each slate game."""
    prev = {g['id']: g.get('odds', {}).get('open') for g in (prev_slate or [])}
    for g in slate:
        o = parsed.get((g['a'], g['h']))
        if not o:
            continue
        c = o['cons']
        now = {k: c.get(k) for k in ('sp', 'tot', 'aml', 'hml')}
        g['odds'] = {'books': o['books'], 'cons': c, 'open': prev.get(g['id']) or {**now, 'ts': stamp}, 'ts': stamp}


def closing_rows(results, parsed, now_utc, before_min=50, after_min=5):
    """Closing lines for logged games kicking off soon that don't have one yet."""
    rows = []
    for r in results:
        if r.get('close_at') or not r.get('kickoff_ts'):
            continue
        k = dt.datetime.fromisoformat(str(r['kickoff_ts']))
        if not (k - dt.timedelta(minutes=before_min) <= now_utc <= k + dt.timedelta(minutes=after_min)):
            continue
        a, h = r['game'].split(' @ ')
        o = parsed.get((a, h))
        if not o:
            continue
        c = o['cons']
        rows.append({**{x: r.get(x) for x in ('game_id', 'season', 'week', 'game', 'kickoff', 'kickoff_ts')},
                     'close_sp': c.get('sp'), 'close_tot': c.get('tot'), 'close_aml': c.get('aml'), 'close_hml': c.get('hml'),
                     'close_at': now_utc.isoformat()})
    return rows


def due_for_close(results, now_utc, before_min=50, after_min=5):
    for r in results:
        if r.get('close_at') or not r.get('kickoff_ts'):
            continue
        k = dt.datetime.fromisoformat(str(r['kickoff_ts']))
        if k - dt.timedelta(minutes=before_min) <= now_utc <= k + dt.timedelta(minutes=after_min):
            return True
    return False
