# Human Word Game Evaluation

A self-contained, static **word game** for collecting real human play data
across multiple languages, plus a leaderboard and animated replay of how
large language models played the same words.

Players pick a language and difficulty, guess a hidden target word in up to
6 attempts (8 for Japanese 4-mora, which is harder) using standard
color-coded letter/mora feedback (green / yellow / red), and every completed
game is recorded. The game page is fully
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
| Japanese   | `wordle_ja` | Kana    | 5 (8 rounds)|
| Japanese (4-mora) | `wordle_jam` | Kana | 4 morae (4 tiles, 8 rounds) |
| Lithuanian | `wordle_lt` | Latin   | 5           |
| Latvian    | `wordle_lv` | Latin   | 5           |
| Portuguese | `wordle_pt` | Latin   | 5           |

Each language has 150 target words in three frequency tiers (high / medium /
low, 50 each) and a full valid-word list used to validate guesses — except
`wordle_jam`, whose finalized 4-mora list ships with **36,850 valid words**
and **147 targets (49 high / 50 medium / 48 low)**. 102 candidates from
the final list are dropped because the 4-tile board cannot express them
(77 trailing-sokuon verb stubs like たずさわっ, 20 archaic kana
ゔ/ゕ/ゖ, 2 double-sokuon words that need 5 tiles, 1 initial small ぁ,
and 2 words — あっらーは, せってぃんぐ — whose mid-word sokuon locks a
full つ into the board mid-input, blocking the last kana). Both stay in
the valid list, so they remain typeable as guesses.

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

> Note: the benchmark LLM runs used **5-kana Japanese** words, so the
> `wordle_ja` (5-kana) edition lines up 1:1 with the benchmark. The newer
> `wordle_jam` edition plays **4-mora** words (4 tiles; a tile may hold 1–2
> kana, e.g. きょ / っぴ / ー) in 8 rounds — it is the harder Japanese
> variant and has no LLM benchmark data yet, so replays/stats show
> "no LLM data" for it.
>
> **`wordle_jam` matching rules (the "simplified keyboard" design):**
> the on-screen keyboard keeps one key per *base* kana, like the 5-kana
> game — voiced kana are never demanded as separate taps, and there is a
> single tsu key (no separate sokuon button). Jam also adds a dedicated
> **small-kana row** (`ゃ ゅ ょ っ`, the four smalls that occur in the jam
> word list) — but the base keys stay, so **either input form is accepted**
> for a yōon/sokuon. The evaluator matches across forms of the same sound:
>
>
> - **が / ば / ぱ all count as は** (dakuten/handakuten folding, per row
>   group, exactly like `wordle_ja`'s keyboard),
> - **the single tsu key emits a sokuon** (っ): it either merges with the
>   next kana into one tile (って) or, when the word has no sokuon, counts
>   as an independent full つ — the 4-mora count resolves which,
> - **yōon are typed as base kana + full ya/yu/yo** (しゃ = し + や): the
>   4-mora count decides whether a pair is a yōon (しゃ, one tile) or two
>   separate morae (し や) — the same count-aware rule as the tsu key,
>   so とうきょう is typed と う き よ う and the keyboard merges き+よ
>   into きょ. A yōon is only possible before a full や/ゆ/よ and not
>   right after a vowel/wa/wo/n (あや is あ+や, やよい is や+よ), which
>   keeps independent ya/yu/yo words typeable (なかよし = な か よ し).
>   The rare words with *two* yōon candidates (e.g. しようしゃ,
>   ふやじょう) are settled by a small pinned lookup built from the
>   word list (17 taps: 13 from the 5-mora list + 4 surfaced by the
>   finalized 4-mora list, whose big-key inputs are each unique), so every
>   word in the list is typeable,
> - **only the *same-size* form is "correct" (green).** A yōon tile is two
>   kana (しゃ); a standalone や is one. So a standalone や typed where the
>   answer has しゃ is **not** green — but the sound *is* in the word, so it
>   lights **yellow as a hint** (never green, never grey). Same for the sokuon:
>   a full つ is not green against a って tile, it's yellow. The *voicing* fold
>   is unaffected (は / ば / ぱ are all one size, so they still match green).
>   On the keyboard this means the small keys (`ゃ ゅ ょ っ`) light
>   **independently** of the big keys (や / つ): typing the big や against a しゃ
>   answers leaves や yellow, and only the exact ゃ / しゃ form greens the small
>   key.
>   **Yellow-reveal:** when that yellow came from a sound matched *inside* a
>   combined answer tile, the tile itself flips to show the answer's exact
>   2-kana form (with an inset ring), so き against えいきょう reads as **きょ** —
>   the board tells you "bound, not standalone" without giving away the
>   position. (Standalone-answer yellows show no reveal; green rules unchanged.)
> - a guess is **valid** when its folded base form (all voiced→base, all
>   sokuon→つ) is in the word list, and it **wins** when that base form
>   equals the answer's (so typing the base form `かんはって` for the
>   voiced answer がんばって is accepted and wins — you cannot type the
>   dakuten, but you don't need to).
>
> Input works by tapping the kana keys or by romaji (`gannbatte` →
> が ん ば って, the tsu key merges into って; `-` is the long vowel ー).
> A yōon/sokuon can be typed two ways, both of which tile identically:
> the base-key form (count-aware merge, e.g. しゃ = し + や) or the dedicated
> small (`しゃ`, `って`). One more composite the finalized list required:
> **sokuon + yōon sharing a base kana** (っきよ must be き + っきょ, the
> 3-kana tile, because the plain っX glue would orphan the よ and leave 5
> tiles) — the tiler emits the composite exactly when the plain glue cannot
> still complete the 4-tile budget.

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
which powers the personal stats overlay). For *centralized* collection it
additionally posts each finished game to `CONFIG.RESULTS_ENDPOINT`, falling
back to `/api/log-result` (served by `server.py`).

- **GitHub Pages** — `CONFIG.RESULTS_ENDPOINT` points at a free
  **Cloudflare Worker** (`collector/worker.js`) that validates the payload
  and appends it to an **R2** bucket (`hwe-results`). A scheduled GitHub
  Actions workflow (`.github/workflows/sync-results.yml`) pulls new
  results from R2 into `human-results.jsonl` every 6 hours.
  To switch on: deploy the Worker (`cd collector && npx wrangler deploy`),
  then set `CONFIG.RESULTS_ENDPOINT` in `templates/index.html` and re-run
  `python3 gen_html.py`. The GitHub repo needs the R2 S3 credentials as
  secrets (`R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_ACCOUNT_ID`).
- **Local / tunneled** — run `server.py` (e.g. behind cloudflared) and
  leave `CONFIG.RESULTS_ENDPOINT` empty; the page's `/api/log-result`
  fallback logs to `human-results.jsonl` on that machine.

Note: R2 must be activated once in the Cloudflare dashboard (it asks for a
card on sign-up even though the free tier is not billed).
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
