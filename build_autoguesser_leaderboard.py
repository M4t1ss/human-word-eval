#!/usr/bin/env python3
"""Build the auto-guesser (dictionary solver) leaderboard.

Reads:
  ../wordle-bench/dict_solver_results.json  — 100-seed solver results (per language)
  llm.json                                  — best LLM per language (context)
  human-leaderboard.html                    — human win rates (context)

Renders templates/autoguesser-leaderboard.html -> autoguesser-leaderboard.html.

Run (after every dict_solver.py run):
    python3 build_autoguesser_leaderboard.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WB = os.path.normpath(os.path.join(HERE, "..", "wordle-bench"))
SRC = os.path.join(WB, "dict_solver_results.json")
LLM = os.path.join(HERE, "llm.json")
HUMAN = os.path.join(HERE, "human-leaderboard.html")
TPL = os.path.join(HERE, "templates", "autoguesser-leaderboard.html")
OUT = os.path.join(HERE, "autoguesser-leaderboard.html")


def load_llm_context():
    try:
        d = json.load(open(LLM, encoding="utf-8"))
    except FileNotFoundError:
        return {}
    out = {}
    for lg, models in (d.get("stats", {}).get("by_lang", {}) or {}).items():
        best_k, best = None, None
        tot_n, tot_w = 0, 0
        for k, s in models.items():
            n = s.get("games", 0)
            wr = s.get("win_rate", 0)
            tot_n += n
            tot_w += n * wr
            if best is None or wr > best:
                best, best_k = wr, k
        out[lg] = {
            "overall": {"n": tot_n, "rate": round(100 * tot_w / tot_n, 1) if tot_n else None},
            "best": ({"name": best_k, "rate": round(100 * best, 1), "n": models[best_k].get("games", 0)}
                     if best is not None else None),
        }
    return out


def load_human_context():
    """Pull the embedded per-language human stats from human-leaderboard.html."""
    try:
        html = open(HUMAN, encoding="utf-8").read()
        m = re.search(r"var DATA = (\{.*?\});\n", html, re.S)
        if not m:
            return {}
        data = json.loads(m.group(1).replace("<\\/", "</"))
        out = {}
        name_map = {
            "Latvian": "wordle_lv", "Japanese": "wordle_jam", "English": "wordle",
            "French": "wordle_fr", "German": "wordle_de", "Portuguese": "wordle_pt",
            "Spanish": "wordle_es", "Estonian": "wordle_et", "Lithuanian": "wordle_lt",
        }
        for lg in data.get("langs", []):
            key = name_map.get(lg.get("name"))
            if key:
                out[key] = {"games": lg.get("games", 0), "rate": lg.get("rate", 0)}
        return out
    except Exception as e:
        print(f"warn: human context: {e}", file=sys.stderr)
        return {}


def main():
    if not os.path.exists(SRC):
        print(f"error: {SRC} not found — run wordle-bench/dict_solver.py first", file=sys.stderr)
        return 1
    sol = json.load(open(SRC, encoding="utf-8"))
    summary = sol["summary"]
    # optional second strategy (info-front) results, merged per language
    info_src = os.path.join(WB, "dict_solver_results_info.json")
    info_summary = {}
    if os.path.exists(info_src):
        info_summary = json.load(open(info_src, encoding="utf-8"))["summary"]
    llm_ctx = load_llm_context()
    human_ctx = load_human_context()

    langs = []
    tot_games = 0
    idents, wins = [], []
    for v, s in summary.items():
        lg = v
        ref = llm_ctx.get(lg, {"overall": None, "best": None})
        best_llm = None
        llm_overall = None
        if ref.get("best"):
            best_llm = {"name": ref["best"]["name"].split("-t")[0],
                        "rate": ref["best"]["rate"], "n": ref["best"]["n"]}
        if ref.get("overall"):
            llm_overall = {"rate": ref["overall"]["rate"], "n": ref["overall"]["n"]}
        human = human_ctx.get(lg)
        # retired/reference variants (e.g. the old 5-kana Japanese) are excluded
        if "5ka" in s["display"]:
            continue
        # guess distribution: counts of wins per guess over all seeds
        dist = {str(k): vv for k, vv in s.get("dist", {}).items()}
        # merge the info-front strategy if we have results for this variant
        si = info_summary.get(v)
        entry = {
            "key": v,
            "display": s["display"],
            "n_words": s["n_words"],
            "n_merged": s.get("n_merged", 0),
            "n": s["n"],
            "n_seeds": s["n_seeds"],
            "n_turns": s["n_turns"],
            "win_rate_mean": round(s["win_rate_mean"], 2),
            "win_rate_std": round(s["win_rate_std"], 2),
            "win_rate_min": round(s["win_rate_min"], 2),
            "win_rate_max": round(s["win_rate_max"], 2),
            "ident_rate_mean": round(s["ident_rate_mean"], 2),
            "ident_rate_std": round(s["ident_rate_std"], 2),
            "avg_turns_wins_mean": round(s["avg_turns_wins_mean"], 3),
            "dist": dist,
            "per_tier": {t: round(s["per_tier_mean"][t]["win_rate_mean"], 1)
                         for t in ("high", "medium", "low")},
            "best_llm": best_llm,
            "llm_overall": llm_overall,
            "human": human,
        }
        if si:
            entry["info"] = {
                "win_rate_mean": round(si["win_rate_mean"], 2),
                "win_rate_std": round(si["win_rate_std"], 2),
                "win_rate_min": round(si["win_rate_min"], 2),
                "win_rate_max": round(si["win_rate_max"], 2),
                "ident_rate_mean": round(si["ident_rate_mean"], 2),
                "ident_rate_std": round(si["ident_rate_std"], 2),
                "avg_turns_wins_mean": round(si["avg_turns_wins_mean"], 3),
                "per_tier": {t: round(si["per_tier_mean"][t]["win_rate_mean"], 1)
                              for t in ("high", "medium", "low")},
            }
        langs.append(entry)
        tot_games += s["n"] * s["n_seeds"]
        idents.append(s["ident_rate_mean"])
        wins.append(s["win_rate_mean"])

    overall = {
        "games": tot_games,
        "langs": len(langs),
        "win_mean": round(sum(wins) / max(1, len(wins)), 1),
        "ident_mean": round(sum(idents) / max(1, len(idents)), 1),
        "gap": round(sum(wins) / max(1, len(wins)) - sum(idents) / max(1, len(idents)), 1),
    }
    info_present = any(l.get("info") for l in langs)
    if info_present:
        iw = [l["info"]["win_rate_mean"] for l in langs if l.get("info")]
        overall["info_win_mean"] = round(sum(iw) / max(1, len(iw)), 1)
    data = {
        "generated": sol.get("generated", ""),
        "base_seed": sol.get("base_seed"),
        "n_seeds": sol.get("n_seeds"),
        "total_seed_games": tot_games,
        "strategy": sol.get("strategy", ""),
        "has_info": info_present,
        "note": sol.get("note", ""),
        "overall": overall,
        "langs": langs,
    }

    tpl = open(TPL, encoding="utf-8").read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = tpl.replace("__DATA__", payload)
    if "__DATA__" in html:
        print("error: __DATA__ placeholder not replaced", file=sys.stderr)
        return 1
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"rendered {OUT} — {len(langs)} languages, {tot_games} seed-games")
    return 0


if __name__ == "__main__":
    sys.exit(main())
