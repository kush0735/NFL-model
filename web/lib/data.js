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
