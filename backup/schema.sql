-- NFL Model database setup (Supabase / Postgres). Saved 2026-12-29.
-- Run this once in a Supabase project's SQL editor to rebuild everything the app and pipeline use.
-- Then run backup/restore_results.py to reload the logged pick history.
-- Needs the pgcrypto extension (Supabase installs it in the "extensions" schema by default).

create extension if not exists pgcrypto with schema extensions;
create schema if not exists nfl;

create table if not exists nfl.kv (
  key text primary key,
  value jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists nfl.results (
  game_id text primary key, season int, week int, game text, kickoff text, kickoff_ts timestamptz,
  ml text, ml_price int, ml_score numeric, spread text, spread_score numeric, ou text, ou_score numeric, top text,
  away_pts int, home_pts int, ml_res text, spread_res text, ou_res text, top_res text,
  logged_at timestamptz not null default now(), graded_at timestamptz,
  close_sp numeric, close_tot numeric, close_aml int, close_hml int, close_at timestamptz
);

-- Write password: only the SHA-256 hash is stored. The token itself is the GitHub secret NFL_INGEST_TOKEN.
-- This hash matches the current token; to use a new token, store sha256(new token) here instead.
create table if not exists nfl.ingest_token (id int primary key, token_hash text not null);
insert into nfl.ingest_token (id, token_hash)
values (1, '2735085c4829b2a931abea6fb7f129ae568e6da695219b02cf7a2065b0ed3d6b')
on conflict (id) do nothing;

create table if not exists nfl.secret (
  name text primary key,
  value text not null,
  updated_at timestamptz not null default now()
);

alter table nfl.kv enable row level security;
alter table nfl.results enable row level security;
alter table nfl.ingest_token enable row level security;
alter table nfl.secret enable row level security;
revoke all on schema nfl from anon, authenticated;

create or replace function nfl.token_ok(p_token text) returns boolean
language sql stable security definer set search_path to '' as $$
  select coalesce((select encode(extensions.digest(p_token, 'sha256'), 'hex') = t.token_hash from nfl.ingest_token t where t.id = 1), false);
$$;

-- Everything the app shows, in one read-only call (works with the public publishable key).
create or replace function public.nfl_app_data()
returns jsonb language sql stable security definer set search_path to '' as $$
  select jsonb_build_object(
    'meta',  (select value from nfl.kv where key = 'meta'),
    'slate', (select value from nfl.kv where key = 'slate'),
    'rank',  (select value from nfl.kv where key = 'rank'),
    'log',   (select value from nfl.kv where key = 'log'),
    'h2h',   (select value from nfl.kv where key = 'h2h'),
    'splits', (select value from nfl.kv where key = 'splits'),
    'results', coalesce((select jsonb_agg(to_jsonb(r) order by r.kickoff_ts, r.game_id) from nfl.results r), '[]'::jsonb),
    'keys', (select jsonb_object_agg(s.name, jsonb_build_object('last4', right(s.value, 4), 'updated_at', s.updated_at)) from nfl.secret s)
  );
$$;

-- Pipeline writes. Locked picks are never overwritten; later rows only fill scores, grades and closing lines.
create or replace function public.nfl_ingest(p_token text, p_kind text, p_data jsonb)
returns jsonb language plpgsql security definer set search_path to '' as $$
declare
  n int := 0;
  r jsonb;
begin
  if not nfl.token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  if p_kind = 'kv' then
    insert into nfl.kv (key, value, updated_at) values (p_data->>'key', p_data->'value', now())
    on conflict (key) do update set value = excluded.value, updated_at = now();
    n := 1;
  elsif p_kind = 'results' then
    for r in select * from jsonb_array_elements(p_data) loop
      insert into nfl.results as x (game_id, season, week, game, kickoff, kickoff_ts, ml, ml_price, ml_score, spread, spread_score,
                               ou, ou_score, top, away_pts, home_pts, ml_res, spread_res, ou_res, top_res, logged_at, graded_at,
                               close_sp, close_tot, close_aml, close_hml, close_at)
      values (r->>'game_id', (r->>'season')::int, (r->>'week')::int, r->>'game', r->>'kickoff', (r->>'kickoff_ts')::timestamptz,
              r->>'ml', (r->>'ml_price')::int, (r->>'ml_score')::numeric, r->>'spread', (r->>'spread_score')::numeric,
              r->>'ou', (r->>'ou_score')::numeric, r->>'top', (r->>'away_pts')::int, (r->>'home_pts')::int,
              r->>'ml_res', r->>'spread_res', r->>'ou_res', r->>'top_res',
              coalesce((r->>'logged_at')::timestamptz, now()), (r->>'graded_at')::timestamptz,
              (r->>'close_sp')::numeric, (r->>'close_tot')::numeric, (r->>'close_aml')::int, (r->>'close_hml')::int,
              (r->>'close_at')::timestamptz)
      on conflict (game_id) do update set
        away_pts = coalesce(excluded.away_pts, x.away_pts),
        home_pts = coalesce(excluded.home_pts, x.home_pts),
        ml_res = coalesce(excluded.ml_res, x.ml_res),
        spread_res = coalesce(excluded.spread_res, x.spread_res),
        ou_res = coalesce(excluded.ou_res, x.ou_res),
        top_res = coalesce(excluded.top_res, x.top_res),
        graded_at = coalesce(excluded.graded_at, x.graded_at),
        close_sp = coalesce(x.close_sp, excluded.close_sp),
        close_tot = coalesce(x.close_tot, excluded.close_tot),
        close_aml = coalesce(x.close_aml, excluded.close_aml),
        close_hml = coalesce(x.close_hml, excluded.close_hml),
        close_at = coalesce(x.close_at, excluded.close_at);
      n := n + 1;
    end loop;
  else
    raise exception 'unknown kind %', p_kind;
  end if;
  return jsonb_build_object('ok', true, 'rows', n);
end; $$;

-- Odds API key saved from the app's Model tab (password = the same token).
create or replace function public.nfl_set_secret(p_token text, p_name text, p_value text)
returns jsonb language plpgsql security definer set search_path to '' as $$
begin
  if not nfl.token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  if p_name not in ('odds_api_key') then
    raise exception 'unknown setting %', p_name;
  end if;
  if length(trim(p_value)) < 16 then
    raise exception 'value looks too short';
  end if;
  insert into nfl.secret (name, value, updated_at) values (p_name, trim(p_value), now())
  on conflict (name) do update set value = excluded.value, updated_at = now();
  return jsonb_build_object('ok', true, 'last4', right(trim(p_value), 4));
end; $$;

create or replace function public.nfl_get_secret(p_token text, p_name text)
returns text language plpgsql security definer set search_path to '' as $$
begin
  if not nfl.token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  return (select value from nfl.secret where name = p_name);
end; $$;

create or replace function public.nfl_check_token(p_token text)
returns boolean language sql security definer set search_path to '' as $$ select nfl.token_ok(p_token); $$;

revoke all on function nfl.token_ok(text) from public, anon, authenticated;
revoke all on function public.nfl_app_data() from public;
revoke all on function public.nfl_ingest(text, text, jsonb) from public;
revoke all on function public.nfl_set_secret(text, text, text) from public;
revoke all on function public.nfl_get_secret(text, text) from public;
revoke all on function public.nfl_check_token(text) from public;
grant execute on function public.nfl_app_data() to anon, authenticated;
grant execute on function public.nfl_ingest(text, text, jsonb) to anon, authenticated;
grant execute on function public.nfl_set_secret(text, text, text) to anon, authenticated;
grant execute on function public.nfl_get_secret(text, text) to anon, authenticated;
grant execute on function public.nfl_check_token(text) to anon, authenticated;
