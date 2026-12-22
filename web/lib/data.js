import { SUPABASE_URL, SUPABASE_KEY } from './config';

export async function loadAppData() {
  const r = await fetch(`${SUPABASE_URL}/rest/v1/rpc/nfl_app_data`, {
    method: 'POST',
    headers: { apikey: SUPABASE_KEY, 'Content-Type': 'application/json' },
    body: '{}',
    cache: 'no-store',
  });
  if (!r.ok) throw new Error(`Data request failed (${r.status})`);
  return r.json();
}

async function rpc(fn, body) {
  const r = await fetch(`${SUPABASE_URL}/rest/v1/rpc/${fn}`, {
    method: 'POST',
    headers: { apikey: SUPABASE_KEY, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const j = await r.json().catch(() => null);
  if (!r.ok) throw new Error(j?.message || `Request failed (${r.status})`);
  return j;
}

export const checkPassword = (token) => rpc('nfl_check_token', { p_token: token });
export const saveSecret = (token, name, value) => rpc('nfl_set_secret', { p_token: token, p_name: name, p_value: value });
