"""Shared helpers: data folder, downloads, Supabase RPC calls."""
import datetime as dt, json, os, urllib.request, urllib.error
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('NFL_DATA', os.path.join(HERE, '..', 'data'))
os.makedirs(DATA, exist_ok=True)
ET = ZoneInfo('America/New_York')

# Public by design: the publishable key can only call the two nfl_ functions.
SUPABASE_URL = os.environ.get('SUPABASE_URL') or 'https://vjfkyyptqngmmeygtbwg.supabase.co'
SUPABASE_KEY = os.environ.get('SUPABASE_PUBLISHABLE_KEY') or 'sb_publishable_MUWACyFRqVd3NOcX7R5xnQ_Tx4063NE'
TOKEN = os.environ.get('NFL_INGEST_TOKEN', '').strip().strip('`"\'').strip()

NFLVERSE = 'https://github.com/nflverse/nflverse-data/releases/download'
GAMES_CSV = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'


def now_et():
    return dt.datetime.now(ET)


def current_season():
    d = now_et().date()
    return d.year if d.month >= 3 else d.year - 1


def download(url, path, retries=3):
    last = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'nfl-model'})
            with urllib.request.urlopen(req, timeout=120) as r, open(path + '.tmp', 'wb') as f:
                f.write(r.read())
            os.replace(path + '.tmp', path)
            return path
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f'download failed: {url}: {last}')


def get_json(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': 'nfl-model'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def rpc(fn, payload):
    req = urllib.request.Request(f'{SUPABASE_URL}/rest/v1/rpc/{fn}', data=json.dumps(payload, default=str).encode(),
                                 headers={'apikey': SUPABASE_KEY, 'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{fn} failed: {e.code} {e.read().decode()[:500]}') from None


def ingest(kind, data):
    if not TOKEN:
        raise RuntimeError('NFL_INGEST_TOKEN is not set (add it as a GitHub Actions secret)')
    return rpc('nfl_ingest', {'p_token': TOKEN, 'p_kind': kind, 'p_data': data})


def app_data():
    return rpc('nfl_app_data', {})
