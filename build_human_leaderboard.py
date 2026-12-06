#!/usr/bin/env python3
"""Build a self-contained human-play leaderboard from human-results.jsonl.

The game records every finished game to a Cloudflare Worker -> R2, and a
GitHub Actions job appends them to human-results.jsonl (one JSON object per
line). This script reads that file and renders human-leaderboard.html, a
static page in the same visual family as the LLM leaderboard.

Run (also run automatically by the sync workflow after every results sync):
    python3 build_human_leaderboard.py
"""
import json
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Glob so the archived EMNLP corpus (human-results-emnlp.jsonl) is included
# alongside the live collector file (human-results.jsonl).
SRC_GLOB = os.path.join(HERE, "human-results*.jsonl")
TPL = os.path.join(HERE, "templates", "human-leaderboard.html")
OUT = os.path.join(HERE, "human-leaderboard.html")

# Flags keyed by language code (subset used by the game).
FLAGS = {
    "wordle": "🇬🇧", "wordle_de": "🇩🇪", "wordle_es": "🇪🇸", "wordle_fr": "🇫🇷",
    "wordle_pt": "🇵🇹", "wordle_et": "🇪🇪", "wordle_lv": "🇱🇻", "wordle_lt": "🇱🇹",
    "wordle_ja": "🇯🇵", "wordle_jam": "🇯🇵",
}
# The 5-kana (wordle_ja) edition was retired; both editions are "Japanese".
JAPANESE_NAMES = {"Japanese", "Japanese (4-mora)", "Japanese (5-kana)"}

# Obvious smoke-test games to keep out of the leaderboard (case-insensitive).
TEST_PAT = re.compile(r"ROXY|TEST|POPLANO|ZZZZZ", re.I)


def display_name(rec):
    """Collapse the retired Japanese editions into a single 'Japanese' label."""
    name = rec.get("lang_name") or rec.get("lang") or "?"
    if name in JAPANESE_NAMES:
        return "Japanese"
    return name


def parse_ts(rec):
    for k in ("timestamp", "logged_at", "started_at"):
        v = rec.get(k)
        if isinstance(v, str) and v:
            return v[:10]
    return None


def load():
    rows = []
    skipped = 0
    files = sorted(glob.glob(SRC_GLOB))
    if not files:
        return rows, skipped
    for src in files:
        is_paper = os.path.basename(src).startswith("human-results-emnlp")
        with open(src, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    skipped += 1
                    continue
                if not isinstance(r, dict):
                    skipped += 1
                    continue
                # sanity: must look like a game result
                if not r.get("lang") or not isinstance(r.get("guess_count"), (int, float)):
                    skipped += 1
                    continue
                if TEST_PAT.search(str(r.get("target_word", ""))):
                    continue  # drop smoke-test games
                # tag by source file (render-time source of truth; the file's own
                # "source":"emnlp" marker stays for provenance when read directly)
                r["source"] = "paper" if is_paper else "live"
                rows.append(r)
    return rows, skipped


def agg_langs(rows):
    by = {}
    for r in rows:
        key = display_name(r)
        d = by.setdefault(key, {
            "name": key,
            "flag": FLAGS.get(r.get("lang"), "🌐"),
            "games": 0, "wins": 0, "guess_sum": 0,
            "high": [0, 0], "medium": [0, 0], "low": [0, 0],
            "words": {}, "first": None, "last": None,
            "dist": {i: [0, 0] for i in range(1, 9)},  # guess -> [wins, losses] (up to 8: Japanese uses 8 guesses)
        })
        d["games"] += 1
        won = 1 if r.get("won") else 0
        d["wins"] += won
        gc = int(r.get("guess_count", 0) or 0)
        d["guess_sum"] += gc
        diff = r.get("difficulty")
        if diff in ("high", "medium", "low"):
            d[diff][0] += 1
            d[diff][1] += won
        if 1 <= gc <= 8:
            d["dist"][gc][0 if won else 1] += 1
        w = str(r.get("target_word", "")).lower()
        wd = d["words"].setdefault(w, {"word": r.get("target_word", ""), "games": 0, "wins": 0, "guess_sum": 0})
        wd["games"] += 1
        wd["wins"] += won
        wd["guess_sum"] += gc
        day = parse_ts(r)
        if day:
            if d["first"] is None or day < d["first"]:
                d["first"] = day
            if d["last"] is None or day > d["last"]:
                d["last"] = day
    return by


def build_data(rows):
    langs = agg_langs(rows)
    # serialize for JS
    out_langs = []
    for d in langs.values():
        words = []
        for w in d["words"].values():
            words.append({
                "word": w["word"], "games": w["games"], "wins": w["wins"],
                "rate": round(100.0 * w["wins"] / w["games"]) if w["games"] else 0,
                "avg": round(w["guess_sum"] / w["games"], 1) if w["games"] else 0,
            })
        words.sort(key=lambda x: (-x["games"], x["rate"], x["word"]))
        out_langs.append({
            "name": d["name"], "flag": d["flag"], "games": d["games"], "wins": d["wins"],
            "rate": round(100.0 * d["wins"] / d["games"]) if d["games"] else 0,
            "avg": round(d["guess_sum"] / d["games"], 1) if d["games"] else 0,
            "high": d["high"], "medium": d["medium"], "low": d["low"],
            "first": d["first"], "last": d["last"], "words": words,
            "dist": {str(i): d["dist"][i] for i in d["dist"]},
        })
    out_langs.sort(key=lambda x: (-x["games"], x["name"]))

    # recent games (last 30) by timestamp
    def ts(r):
        for k in ("timestamp", "logged_at", "started_at"):
            if r.get(k):
                return r[k]
        return ""
    recent = sorted(rows, key=ts, reverse=True)[:30]
    recent_out = [{
        "date": parse_ts(r) or "",
        "name": display_name(r),
        "flag": FLAGS.get(r.get("lang"), "🌐"),
        "word": r.get("target_word", ""),
        "difficulty": r.get("difficulty", ""),
        "guesses": int(r.get("guess_count", 0) or 0),
        "won": bool(r.get("won")),
    } for r in recent]

    all_days = sorted(parse_ts(r) for r in rows if parse_ts(r))

    # Play style (info-gain vs clue-following) from analyze_playstyle.py, keyed by
    # this board's language display names. Only live sessions carry guess sequences
    # (the 61k EMNLP corpus does not), so per-language n is small — the page flags it.
    playstyle = None
    psp = os.path.join(HERE, "playstyle.json")
    if os.path.exists(psp):
        try:
            ps = json.load(open(psp, encoding="utf-8"))
            by_disp = {}
            for code, a in (ps.get("human_by_lang") or {}).items():
                disp = LLM_LANG_NAMES.get(code, code)
                by_disp[disp] = a
            if by_disp:
                playstyle = {"generated": ps.get("generated"), "n_sessions": ps.get("n_human_sessions"), "by_lang": by_disp}
        except Exception as e:
            print(f"warning: could not read playstyle.json ({e}); play-style panel disabled")

    return {
        "total": len(rows),
        "live_total": sum(1 for r in rows if r.get("source") != "paper"),
        "paper_total": sum(1 for r in rows if r.get("source") == "paper"),
        "llm": load_llm_stats(),
        "playstyle": playstyle,
        "langs": out_langs,
        "recent": recent_out,
        "first_day": all_days[0] if all_days else None,
        "last_day": all_days[-1] if all_days else None,
        "generated": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


# Benchmark language keys -> display names (same as the game's GAME_DATA).
LLM_LANG_NAMES = {
    "wordle": "English", "wordle_de": "German", "wordle_es": "Spanish",
    "wordle_fr": "French", "wordle_pt": "Portuguese", "wordle_et": "Estonian",
    "wordle_lv": "Latvian", "wordle_lt": "Lithuanian",
    "wordle_ja": "Japanese (5-kana, retired)", "wordle_jam": "Japanese",
}


def _weighted(models_map):
    """Games-weighted (win_rate, avg_guesses) for a {model: stats} map."""
    tot = 0
    wsum = 0.0
    gsum = 0.0
    for st in (models_map or {}).values():
        n = st.get("games", 0)
        tot += n
        wsum += n * st.get("win_rate", 0)
        gsum += n * st.get("avg_guesses", 0)
    return (round(100.0 * wsum / tot) if tot else None,
            round(gsum / tot, 2) if tot else None)


def load_llm_stats():
    """Aggregate the LLM benchmark (llm.json) into overall + per-language
    reference points for the charts: a games-weighted (rate, avg) and a
    per-model list per language. Returns None when llm.json is absent
    (the page handles that gracefully)."""
    p = os.path.join(HERE, "llm.json")
    if not os.path.exists(p):
        return None
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        print(f"warning: could not read llm.json ({e}); LLM reference points disabled")
        return None
    stats = d.get("stats", {})
    ovr = _weighted(stats.get("overall"))
    by_lang = {}
    for code, mm in (stats.get("by_lang") or {}).items():
        rate, avg = _weighted(mm)
        models = [{"key": m, "name": m, "rate": round(st.get("win_rate", 0) * 100),
                   "avg": st.get("avg_guesses", 0)}
                  for m, st in (mm or {}).items() if st.get("games", 0) > 0]
        by_lang[code] = {"name": LLM_LANG_NAMES.get(code, code), "rate": rate,
                         "avg": avg, "models": models}
    return {"overall": {"rate": ovr[0], "avg": ovr[1]}, "by_lang": by_lang}


def main():
    if not glob.glob(SRC_GLOB):
        print(f"error: no {SRC_GLOB} files found", file=sys.stderr)
        return 1
    rows, skipped = load()
    if not rows:
        print("error: no valid results to render", file=sys.stderr)
        return 1
    data = build_data(rows)
    with open(TPL, encoding="utf-8") as f:
        tpl = f.read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = tpl.replace("__DATA__", payload)
    if "__DATA__" in html:
        print("error: __DATA__ placeholder not replaced", file=sys.stderr)
        return 1
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"rendered {OUT} — {data['total']} games, {len(data['langs'])} languages (skipped {skipped} bad lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
