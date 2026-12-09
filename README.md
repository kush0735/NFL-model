# NFL Model

Weekly NFL projections, picks and graded results, as a phone-first web app.

- **web/**: the Next.js app (deployed on Vercel, root directory `web`). It reads everything from one Supabase function, `nfl_app_data()`, using the public publishable key. That key can only read.
- **pipeline/**: the Python model. It pulls nflverse play-by-play, injuries and schedules, fits opponent-adjusted ratings and the points model, blends with the market (25% model / 75% market, 4-point cap), applies the total bias correction and key-number grids, then scores spread, total and moneyline picks 0–10.
- **.github/workflows/**: the automation. Nothing runs by hand.

## Schedule (GitHub Actions)

| Workflow | When | What |
|---|---|---|
| `build.yml` | Daily 8:47 AM ET, plus Wednesday ~12:05 PM ET | Downloads data, refits, rebuilds the slate, research tables and injuries, publishes to Supabase |
| `gameday.yml` | Every 30 minutes | Locks picks shortly before kickoff and grades games about 3 hours after kickoff once final scores are in |

Locked picks are never overwritten; grading only fills in scores and results.

## Setup

1. GitHub repo secret `NFL_INGEST_TOKEN`: the write token for `nfl_ingest()`. Only its SHA-256 hash is stored in the database.
2. Vercel project with root directory `web`. Optional env vars `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (defaults are built in).

## Database

Supabase project xG, private schema `nfl`:

- `nfl.kv`: slate, meta, rankings, game logs, head-to-head (JSON blobs).
- `nfl.results`: one row per game with the locked picks, final score and W/L/P grades.
- `public.nfl_app_data()`: read-only, callable with the publishable key.
- `public.nfl_ingest(token, kind, data)`: write path used by the pipeline.

## Local run

```bash
cd pipeline && pip install -r requirements.txt
python build.py --dry-run      # build everything into ../data/out without publishing
cd ../web && npm install && npm run dev
```
