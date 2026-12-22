// Tests an Odds API key before it is saved. The /sports list does not use any credits.
export async function POST(req) {
  let key = '';
  try { key = String((await req.json()).key || '').trim(); } catch {}
  if (key.length < 16) return Response.json({ ok: false, error: 'That key looks too short.' }, { status: 400 });
  try {
    const r = await fetch(`https://api.the-odds-api.com/v4/sports?apiKey=${encodeURIComponent(key)}`, { cache: 'no-store' });
    const remaining = r.headers.get('x-requests-remaining');
    const used = r.headers.get('x-requests-used');
    if (r.ok) return Response.json({ ok: true, remaining, used });
    let msg = '';
    try { msg = (await r.json()).message || ''; } catch {}
    return Response.json({ ok: false, error: msg || `The Odds API rejected the key (${r.status}).` });
  } catch {
    return Response.json({ ok: false, error: 'Could not reach the Odds API. Try again.' }, { status: 502 });
  }
}
