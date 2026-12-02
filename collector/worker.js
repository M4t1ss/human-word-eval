/* Word Game human-play results collector.
 *
 * The static game page (GitHub Pages) POSTs a result object after each game:
 *   { lang, lang_name, difficulty, target_word, guess_count, won, guesses, timestamp }
 * This Worker validates it and appends one JSONL line to an R2 bucket under
 * results/YYYY/MM/DD/ so a GitHub Actions job can batch-sync them into the
 * repo's human-results.jsonl.
 *
 * Free tier notes: 100k req/day, R2 10GB / 1M ops / no egress fees.
 */

const ALLOWED_ORIGINS = [
  'https://m4t1ss.github.io',
  'http://localhost',
  'http://127.0.0.1',
];

function json(status, obj, origin) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: corsHeaders(origin),
  });
}

function corsHeaders(origin) {
  const allowed =
    ALLOWED_ORIGINS.includes(origin) ||
    origin.startsWith('http://localhost') ||
    origin.startsWith('http://127.0.0.1');
  return {
    'Access-Control-Allow-Origin': allowed ? origin : 'null',
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
  };
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get('origin') || '';

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders(origin) });
    }
    if (request.method === 'GET') {
      return json(200, { ok: true }, origin);
    }
    if (request.method !== 'POST') {
      return json(405, { error: 'method not allowed' }, origin);
    }

    let body;
    try {
      body = await request.text();
    } catch (e) {
      return json(400, { error: 'unreadable body' }, origin);
    }
    if (body.length > 10 * 1024) {
      return json(413, { error: 'payload too large' }, origin);
    }

    let r;
    try {
      r = JSON.parse(body);
    } catch (e) {
      return json(400, { error: 'invalid json' }, origin);
    }

    // Minimal validation — same fields server.py logs.
    if (
      typeof r !== 'object' || r === null ||
      typeof r.lang !== 'string' ||
      typeof r.target_word !== 'string' ||
      typeof r.guess_count !== 'number' ||
      !Array.isArray(r.guesses) ||
      r.guesses.length > 8 // wordle_jam plays up to 8 rounds; other langs up to 6
    ) {
      return json(400, { error: 'bad payload' }, origin);
    }

    const ts = r.timestamp instanceof Date ? r.timestamp : new Date(r.timestamp || Date.now());
    const y = ts.getUTCFullYear();
    const m = String(ts.getUTCMonth() + 1).padStart(2, '0');
    const d = String(ts.getUTCDate()).padStart(2, '0');
    const key = `results/${y}/${m}/${d}/${Date.now()}-${Math.random()
      .toString(36)
      .slice(2, 10)}.jsonl`;

    await env.RESULTS.put(key, JSON.stringify(r) + '\n');
    return json(200, { status: 'ok' }, origin);
  },
};
