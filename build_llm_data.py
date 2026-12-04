#!/usr/bin/env python3
"""Build llm.json from wordle-bench experiment results.

Scans a results tree of the shape:
    <root>/<model>/<lang>/<experiment>/instance_NNNNN/{instance.json,interactions.json}
and produces a single self-contained JSON file consumed by:
  - the post-game LLM replay on the game page
  - the leaderboard page (leaderboard.html)

Usage:
    python3 build_llm_data.py --results-root /path/to/emnlp-paper/data/results --out llm.json

The output is intentionally compact: one record per (model, game) with the
guess sequence and outcome, plus precomputed aggregate stats for the
leaderboard and per-language summaries for the replay sidebar.

Turn colors are extracted from the benchmark's own feedback strings
(the ground truth of what each model saw), stored per turn as
[guess, [green|yellow|grey x5]].

Rejected (invalid) attempts are written to a sibling file
(<out> minus .json + -rejects.json, e.g. llm-rejects.json):
    { [lang]: { [wordLower]: { [modelKey]: [[guessOrNull, reasonCode, turnIdx], ...] } } }
where reasonCode is 0=not a valid word, 1=wrong length, 2=format/parse
error, and turnIdx = number of valid turns already completed when the
rejection happened (so the replay can interleave them chronologically).
"""
import argparse
import collections
import datetime
import glob
import json
import os
import sys

TIER_MAP = {
    "high_frequency_words_no_clue_no_critic": "high",
    "medium_frequency_words_no_clue_no_critic": "medium",
    "low_frequency_words_no_clue_no_critic": "low",
}

# Per-language feedback color tokens as emitted by the benchmark's GuessValidator.
# Verified exhaustively against the full result tree (22,950 games, 9 languages).
# Japanese green is U+7DD1 (legacy form) as written by the benchmark, not U+7FA4.
GREEN_TOKEN = {
    "wordle": "green", "wordle_de": "gr\u00fcn", "wordle_es": "verde", "wordle_et": "roheline",
    "wordle_fr": "vert", "wordle_ja": "\u7dd1", "wordle_jam": "\u7dd1", "wordle_lt": "\u017ealia", "wordle_lv": "za\u013c\u0161", "wordle_pt": "verde",
}
YELLOW_TOKEN = {
    "wordle": "yellow", "wordle_de": "gelb", "wordle_es": "amarillo", "wordle_et": "kollane",
    "wordle_fr": "jaune", "wordle_ja": "\u9ec4", "wordle_jam": "\u9ec4", "wordle_lt": "geltona", "wordle_lv": "dzeltens", "wordle_pt": "amarelo",
}

import re as _re
_FB_RE = _re.compile(r"(\S+)<([^>]+)>")

# Per-language guess tag as written by the models (from the game prompt).
GUESS_TAG = {
    "wordle": r"guess\s*:",
    "wordle_de": r"rateversuch\s*:",
    "wordle_es": r"intento\s*:",
    "wordle_et": r"pakkumine\s*:",
    "wordle_fr": r"tentative\s*:",
    "wordle_ja": r"\u6b21\u306e\u63a8\u7d04\s*[:\uff1a]",
    "wordle_jam": r"\u63a8\u7d04\s*[:\uff1a]",
    "wordle_lt": r"sp\u0117jimas\s*:",
    "wordle_lv": r"min\u0113jums\s*:",
    "wordle_pt": r"palpite\s*:",
}


def rejection_reason_code(text, lang=""):
    """Classify a benchmark rejection message: 0=invalid word, 1=wrong length, 2=format."""
    if lang == "wordle_jam":
        # Japanese: classify on the error-reason line only. The boilerplate that
        # follows every reprompt mentions both モーラ and ちょうど, so scanning the
        # whole message would misclassify format errors as length errors.
        reason = text.split("\u30a8\u30e9\u30fc:", 1)[1] if "\u30a8\u30e9\u30fc:" in text else text
        reason = reason.split("\n", 1)[0]
        if "\u30ea\u30b9\u30c8" in reason or "\u5358\u8a9e" in reason:
            return 0  # not in the game's word list
        if "\u30e2\u30fc\u30e9" in reason or "\u3058\u3087\u3046\u3060" in reason or "\u9577\u3055" in reason:
            return 1  # wrong mora count
        return 2  # format
    sl = text.lower()
    if any(k in sl for k in ("length", "l\u00e4nge", "longitud", "pikkus", "ilgis", "garum")):
        return 1
    if any(k in sl for k in ("valid", "g\u00fcltig", "v\u00e1lida")):
        return 0
    return 2


def extract_rejections(it, langname):
    """Chronological rejected attempts as [guessOrNull, reasonCode, turnIdx].

    Walks the interaction turns: a player response is followed either by a
    GM metadata message with guess_feedback (valid turn) or one without
    (rejection). turnIdx counts how many valid turns had completed by then.
    """
    tag_re = _re.compile(GUESS_TAG.get(langname, r"guess\s*:"), _re.M | _re.I)
    out = []
    pending = None
    valid_done = 0
    for msgs in it.get("turns") or []:
        for m in msgs:
            act = m.get("action") or {}
            if m.get("from") == "Player 1" and act.get("type") == "get message":
                content = act.get("content", "")
                mm = tag_re.search(content)
                if mm:
                    val = content[mm.end():].split("\n")[0].strip().strip("\u00ab\u00bb\"'").strip()
                    pending = val[:16] if val else None
                else:
                    pending = None  # no guess tag -> text not recoverable
            elif m.get("from") == "GM" and act.get("type") == "metadata":
                c = act.get("content", "")
                if "guess_feedback" in c:
                    valid_done += 1
                    pending = None
                else:
                    out.append([pending, rejection_reason_code(c, langname), valid_done])
                    pending = None
    return out


def parse_feedback(fb, lang):
    """Parse a benchmark feedback string like 'z<sarkans> i<dzeltens> ...' into (guess, [colors])."""
    parts = _FB_RE.findall(fb)
    if not parts:
        return None
    guess = "".join(ch for ch, _tok in parts)
    green = GREEN_TOKEN.get(lang)
    yellow = YELLOW_TOKEN.get(lang)
    colors = []
    for _ch, tok in parts:
        if tok == green:
            colors.append("green")
        elif tok == yellow:
            colors.append("yellow")
        else:
            colors.append("grey")
    return guess, colors


def flatten(rows):
    """Flatten the list-of-(list|str) guess/feedback structure to a flat list of str."""
    out = []
    for row in rows or []:
        if isinstance(row, list):
            out.extend(x for x in row if isinstance(x, str))
        elif isinstance(row, str):
            out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-root", required=True)
    ap.add_argument("--out", default="llm.json")
    args = ap.parse_args()

    root = args.results_root.rstrip("/")
    # lang -> word(lower) -> model -> play
    games = collections.defaultdict(lambda: collections.defaultdict(dict))
    model_info = {}
    n = 0
    n_bad = 0
    n_fb_guess_mismatch = 0

    model_dirs = sorted(
        d for d in glob.glob(os.path.join(root, "*"))
        if os.path.isdir(d) and not os.path.basename(d).endswith(".zip")
    )
    for mdir in model_dirs:
        model = os.path.basename(mdir)
        info = model_info.setdefault(model, {"display": model})
        for lang in glob.glob(os.path.join(mdir, "wordle*")):
            if not os.path.isdir(lang):
                continue
            langname = os.path.basename(lang)
            for exp in glob.glob(os.path.join(lang, "*")):
                if not os.path.isdir(exp):
                    continue
                tier = TIER_MAP.get(os.path.basename(exp))
                if tier is None:
                    continue
                for inst in glob.glob(os.path.join(exp, "instance_*")):
                    ij_path = os.path.join(inst, "instance.json")
                    it_path = os.path.join(inst, "interactions.json")
                    if not (os.path.isfile(ij_path) and os.path.isfile(it_path)):
                        n_bad += 1
                        continue
                    try:
                        ij = json.load(open(ij_path))
                        it = json.load(open(it_path))
                    except Exception:
                        n_bad += 1
                        continue
                    word = ij.get("target_word")
                    if not word:
                        n_bad += 1
                        continue
                    guesses = flatten(it.get("Guesser Guesses"))
                    result = "win" if it.get("Success") else ("aborted" if it.get("Aborted") else "loss")
                    # Turns = (guess, colors) parsed from the benchmark's own feedback
                    # strings — the ground truth of what each model saw.
                    turns = []
                    for fb in flatten(it.get("Guesser Feedbacks")):
                        parsed = parse_feedback(fb, langname)
                        if parsed:
                            turns.append(list(parsed))
                    # sanity: feedback-parsed guesses should match the guessed list
                    if [t[0] for t in turns] != guesses and len(turns) == len(guesses):
                        n_fb_guess_mismatch += 1
                    # enrich model info from player_models (once per model)
                    if info["display"] == model:
                        for p in (it.get("player_models") or {}).values():
                            info["display"] = p.get("model_name", model)
                            if p.get("parameters"):
                                info["params"] = p.get("parameters")
                            if p.get("huggingface_id"):
                                info["hf"] = p.get("huggingface_id")
                            info["open_weight"] = bool(p.get("open_weight"))
                            break
                    play = {"t": turns, "r": result, "gc": len(turns), "tr": tier,
                            "x": extract_rejections(it, langname)}
                    games[langname][word.lower()].setdefault(model, play)
                    n += 1

    # ---- rejections payload (sibling file) ----
    rej_payload = {}
    n_rej = 0
    for lang, words in games.items():
        for word, entries in words.items():
            for m, p in entries.items():
                if p["x"]:
                    rej_payload.setdefault(lang, {}).setdefault(word, {})[m] = p["x"]
                    n_rej += sum(1 for _ in p["x"])
    rej_path = args.out[:-5] + "-rejects.json" if args.out.endswith(".json") else args.out + ".rejects.json"
    with open(rej_path, "w", encoding="utf-8") as f:
        json.dump(rej_payload, f, ensure_ascii=False, separators=(",", ":"))
    rej_size = os.path.getsize(rej_path)

    # ---- aggregate stats ----
    def agg(lang_key):
        words = games.get(lang_key, {}) if lang_key else games
        by_model = collections.defaultdict(lambda: {"games": 0, "wins": 0, "turns": 0, "aborted": 0, "one_guess_wins": 0})
        lang_iter = games.items() if lang_key is None else [(lang_key, games[lang_key])]
        for lk, words in lang_iter:
            for word, entries in words.items():
                for m, p in entries.items():
                    a = by_model[m]
                    a["games"] += 1
                    if p["r"] == "win":
                        a["wins"] += 1
                        if p["gc"] == 1:
                            a["one_guess_wins"] += 1
                    a["turns"] += p["gc"]
                    if p["r"] == "aborted":
                        a["aborted"] += 1
        out = {}
        for m, a in by_model.items():
            g = a["games"] or 1
            out[m] = {
                "games": a["games"],
                "win_rate": round(a["wins"] / g, 4),
                "avg_guesses": round(a["turns"] / g, 3),
                "aborted": a["aborted"],
                "one_guess_wins": a["one_guess_wins"],
            }
        return out

    stats = {"overall": agg(None)}
    stats["by_lang"] = {lang: agg(lang) for lang in sorted(games)}
    # per tier (aggregated across all languages)
    by_tier = {}
    for tier in ("high", "medium", "low"):
        by_model = collections.defaultdict(lambda: {"games": 0, "wins": 0, "turns": 0, "aborted": 0})
        for lang in games:
            for word, entries in games[lang].items():
                for m, p in entries.items():
                    if p["tr"] != tier:
                        continue
                    a = by_model[m]
                    a["games"] += 1
                    if p["r"] == "win":
                        a["wins"] += 1
                    a["turns"] += p["gc"]
                    if p["r"] == "aborted":
                        a["aborted"] += 1
        by_tier[tier] = {
            m: {
                "games": a["games"],
                "win_rate": round(a["wins"] / (a["games"] or 1), 4),
                "avg_guesses": round(a["turns"] / (a["games"] or 1), 3),
                "aborted": a["aborted"],
            }
            for m, a in by_model.items()
        }
    stats["by_tier"] = by_tier

    # ---- games payload ----
    payload_games = {}
    for lang, words in games.items():
        payload_games[lang] = {
            word: {
                "t": next(iter(entries.values()))["tr"],
                "p": {m: [p["t"], p["r"], p["gc"]] for m, p in entries.items()},
            }
            for word, entries in words.items()
        }

    model_order = sorted(model_info.keys())
    out = {
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "n_games": n,
        "n_bad": n_bad,
        "models": [
            {
                "key": m,
                "name": model_info[m].get("display", m),
                "params": model_info[m].get("params"),
                "hf": model_info[m].get("hf"),
                "open_weight": model_info[m].get("open_weight"),
            }
            for m in model_order
        ],
        "stats": stats,
        "games": payload_games,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    size = os.path.getsize(args.out)
    print(f"games: {n} (skipped {n_bad}), models: {len(model_order)}, langs: {len(games)}")
    print(f"rejected attempts: {n_rej} -> {rej_path} ({rej_size/1024/1024:.2f} MB)")
    print(f"feedback-vs-guesses mismatches (length-aligned): {n_fb_guess_mismatch}")
    print("models:")
    for m in model_order:
        i = model_info[m]
        print(f"  {m:35s} {i.get('display',''):28s} {i.get('params','')}")
    print(f"wrote {args.out} ({size/1024/1024:.2f} MB)")


if __name__ == "__main__":
    main()
