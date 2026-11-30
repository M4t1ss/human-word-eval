# Human Word Game Evaluation

A self-contained, static **word game** for collecting real human play data
across multiple languages, plus a leaderboard and animated replay of how
large language models played the same words.

Players pick a language and difficulty, guess a hidden target word in up to
6 attempts using standard color-coded letter feedback (green / yellow /
red), and every completed game is recorded. The game page is fully
client-side — it only POSTs finished games to `/api/log-result` when a
server is running, and works fine as a static GitHub Pages site otherwise.

## Languages

| Language   | Code        | Script  | Word length |
|------------|-------------|---------|-------------|
| English    | `wordle`    | Latin   | 5           |
| German     | `wordle_de` | Latin   | 5           |
| Spanish    | `wordle_es` | Latin   | 5           |
| Estonian   | `wordle_et` | Latin   | 5           |
| French     | `wordle_fr` | Latin   | 5           |
| Japanese   | `wordle_ja` | Kana    | 4           |
| Lithuanian | `wordle_lt` | Latin   | 5           |
| Latvian    | `wordle_lv` | Latin   | 5           |
| Portuguese | `wordle_pt` | Latin   | 5           |

Each language has 150 target words in three frequency tiers (high / medium /
low, 50 each) and a full valid-word list used to validate guesses.

## Running

Requires Python 3 (standard library only).

```bash
python3 server.py
```

Open `http://localhost:8765` (port configurable via `WORDLE_PORT`). The
server binds to `0.0.0.0`, is threaded, and sends CORS headers — so it also
works behind a cloudflared tunnel. The game page itself does not depend on
the server; it records to `localStorage` either way and posts to
`/api/log-result` when reachable.

### API endpoints

| Method | Path               | Purpose                              |
|--------|--------------------|--------------------------------------|
| GET    | `/`                | Serve the game page                  |
| GET    | `/api/languages`   | Languages + target counts            |
| GET    | `/api/log-stats`   | Summary of recorded games            |
| POST   | `/api/start-game`  | Begin a game (`lang`, `difficulty`)  |
| POST   | `/api/guess`       | Submit a guess, get color feedback   |
| POST   | `/api/check-word`  | Check if a guess is a valid word     |
| POST   | `/api/log-result`  | Log a finished game to the JSONL     |

## LLM replays & leaderboard

### Post-game LLM replay

When a game ends, the result overlay offers **"🤖 See how LLMs played"** —
an animated replay of how each LLM played *the exact word you just played*.
Every model gets a mini-board; its recorded guesses fill in and flip to the
exact colors the model received during the benchmark (parsed from the
benchmark's own feedback strings, so the replay is faithful to what each
model actually saw). A side panel shows each LLM's average results for that
language, with a 0.5×–4× speed control and a replay button.

> Note: the benchmark LLM runs used **5-character Japanese** words, while
> this game's Japanese edition uses 4 characters (the base game version
> that was preferred). Replays match on the exact target word, so for
> Japanese you'll typically see "No recorded LLM games for this word" —
> all other languages line up 1:1 with the benchmark.

### LLM leaderboard

`leaderboard.html` (linked from the game page) shows:

- overall win-rate bars for every model,
- win rate by word frequency (high / medium / low),
- a model × language win-rate heatmap,
- a full detail table (games, win %, avg guesses, 1-guess wins, aborts).

### llm.json / llm-rejects.json — the shared data files

Both features read static files generated from the wordle-bench /
benchmark result tree by `build_llm_data.py`:

```bash
python3 build_llm_data.py --results-root /path/to/data/results --out llm.json
```

which writes **`llm.json`** (games, turns, stats — used by the replay
boards and the leaderboard) and **`llm-rejects.json`** (every *rejected*
attempt each model made — wrong length, not a valid word, or unparseable —
with the exact invalid guess and the moment it happened). The replay
animates those as shaking tiles with a red toast between the normal rows,
so you can watch a model flail before it gets a valid guess out.

Adding new models: run new benchmark games into the same folder layout
(`<model>/<lang>/<experiment>/instance_NNNNN/`), re-run the script, and
commit the new `llm.json` + `llm-rejects.json` — the replay and leaderboard
pick them up with no code changes. The leaderboard also has a
"Load llm.json…" button to preview a file from your computer without
republishing.

## Human-play results collection

The game page always saves results to the player's browser (localStorage,
powers the personal stats overlay). For *centralized* collection the page
posts each finished game to `CONFIG.RESULTS_ENDPOINT` (and falls back to
`/api/log-result`, which `server.py` serves).

- **GitHub Pages (default)** — results go to a small collector
  (`collector/server.py`) running on `server-4gpu` behind a cloudflared
  quick tunnel. A supervisor (`collector/run-loop.sh`, user crontab
  `@reboot`) keeps the collector + tunnel alive, pushes new results back
  into `human-results.jsonl` every ~30 min, and — because quick-tunnel
  URLs change on every restart — auto-updates `CONFIG.RESULTS_ENDPOINT`
  in this repo and re-pushes, so the Pages page republishes with the new
  URL automatically.
- **Local / tunneled** — run `server.py` instead; the page's
  `/api/log-result` fallback handles logging and the endpoint is ignored.
- **Cloudflare Worker alternative** — `collector/worker.js` +
  `wrangler.toml` implement the same `/log` contract on Workers + R2 if a
  stable URL is preferred (needs R2 enabled in the CF dashboard).

Ops (on `server-4gpu`): `~/hwe-collector/` holds the running collector,
`data/` its results; logs: `supervisor.log`, `collector.log`,
`tunnel.log`. Kill the supervisor with `pkill -f hwe-collector/run-loop.sh`;
restart with `setsid nohup bash ~/hwe-collector/run-loop.sh >>
~/hwe-collector/supervisor.log 2>&1 &`.

## Repository layout

```
index.html            Game page (static entry point, GitHub Pages)
templates/index.html  Same page, canonical source of the inlined word data
leaderboard.html      LLM leaderboard (static)
llm-replay.js         Post-game LLM replay widget
llm.json              LLM benchmark data (replay + leaderboard)
llm-rejects.json      rejected/invalid LLM attempts (replay animation)
build_llm_data.py     Generates both files from a benchmark result tree
gen_html.py           Syncs game-data.json / embedded_data.json / index.html
                      from the inlined data in templates/index.html
server.py             Optional HTTP server (game recording + static serving)
game-data.json        {"languages": {...}} dataset used by server.py
embedded_data.json    Flat {lang: {...}} view of the same dataset
human-results.jsonl   Recorded human game results (one JSON object per line)
```

## Recorded data

Finished games append one JSON object per line to `human-results.jsonl`:

```json
{
  "lang": "wordle_lv",
  "lang_name": "Latvian",
  "difficulty": "high",
  "target_word": "veikt",
  "guess_count": 6,
  "won": true,
  "guesses": ["kedas", "saule", "saule", "penis", "laiks", "veikt"],
  "session_id": "f10fbf27e07e9f80",
  "started_at": "2026-05-27T09:07:25.949664+00:00",
  "logged_at": "2026-05-27T09:09:03.669213+00:00"
}
```

The game page also keeps results in `localStorage` (for the in-page Stats
panel) and can export them as `human-wordle-results.json`.

## GitHub Pages

Everything is static, so the repo hosts as-is on GitHub Pages:
**Settings → Pages → Deploy from a branch → `main` / root**.

- Game (with post-game LLM replay): the repo root
- Leaderboard: `/leaderboard.html`

(`server.py` is only needed if you want to record play data over HTTP; the
game page does not call any server endpoint except the fire-and-forget
`/api/log-result`.)
