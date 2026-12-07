#!/usr/bin/env python3
"""Per-word autoguesser + human stats for the game's result screen.

Runs the wordle-bench dict_solver (the same deterministic dictionary solver
behind autoguesser-leaderboard.html) over every game target word, with the
published seed set (100 seeds) for BOTH strategies, and aggregates per word.
Also folds in the already-collected human plays (human-results.jsonl).

solver.json -> {
  "generated": ..., "n_seeds": 100,
  "strategies": ["random", "info"],
  "by_lang": {
    "wordle": {
      "strategies": {
        "random": {"about": {"wr": 98.0, "avg": 4.2, "min": 2}, ...},
        "info":   {"about": {...}, ...}
      },
      "human": {"about": {"n": 5, "wins": 4, "win_rate": 80.0, "avg": 3.5}, ...}
    },
    ...
  }
}

The game's target pool is exactly the benchmark's target set (verified
2026-12-07), so every playable word has data here.

Re-run after any dict_solver.py change or word-list change:
    python3 build_solver_data.py
"""
import importlib.util
import json
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
WB = os.path.normpath(os.path.join(HERE, "..", "wordle-bench"))
HUMAN = os.path.join(HERE, "human-results.jsonl")
OUT = os.path.join(HERE, "solver.json")
N_SEEDS = 100

spec = importlib.util.spec_from_file_location("dict_solver", os.path.join(WB, "dict_solver.py"))
ds = importlib.util.module_from_spec(spec)
sys.modules["dict_solver"] = ds
spec.loader.exec_module(ds)


def _worker(args):
    """One (variant, seed, strategy) run, mirroring dict_solver._worker but
    returning only the compact per-game list we need (keeps IPC light)."""
    import contextlib
    import io
    import random as _random
    v, seed, strategy = args
    data = ds.load_variant(v)
    rng = _random.Random(f"{seed}-{v}-{strategy}")
    idx_of = {w: i for i, w in enumerate(data["words"])}
    targets = []
    for exp in data["experiments"]:
        tier = exp["name"].split("_frequency")[0]
        for g in exp["game_instances"]:
            targets.append((g["target_word"], tier, idx_of[g["target_word"]]))
    if strategy == "info":
        import numpy as np
        ds.WIDTH = np.array([len(k) for k in data["key"]], dtype=np.int64)
        ds.n_units_global = data["n_units"]
        with contextlib.redirect_stderr(io.StringIO()):
            res = ds.simulate_info(data, targets, rng)
    else:
        pool = [i for i, k in enumerate(data["key"]) if len(set(k)) == len(k)]
        with contextlib.redirect_stderr(io.StringIO()):
            res = ds.simulate(data, targets, rng, pool)
    return v, [(g["target"], g["outcome"], g["turns"]) for g in res]


def _aggregate(per_seed_lists, n_seeds):
    """per_seed_lists: list of 100 lists of (target, outcome, turns).

    A target may occur more than once inside a single seed's benchmark set
    (e.g. EN 'their' — a benchmark data quirk); count it once per seed, so
    that a word that appears in k of 100 seeds can still reach 100%.
    """
    per_word = {}
    for games in per_seed_lists:
        per_seed = {}  # word -> best (outcome_rank, turns)
        for target, outcome, turns in games:
            rank = 1 if outcome == "win" else 0
            best = per_seed.get(target)
            if best is None or rank > best[0] or (rank == best[0] and rank and turns < best[1]):
                per_seed[target] = (rank, turns if rank else None)
        for target, (rank, turns) in per_seed.items():
            w = per_word.setdefault(target, [0, 0.0, None])
            if rank:
                w[0] += 1
                w[1] += turns
                w[2] = turns if w[2] is None else min(w[2], turns)
    out = {}
    for word, (wins, turns_sum, best) in per_word.items():
        out[word] = {
            "wr": round(100.0 * wins / n_seeds, 1),
            "avg": round(turns_sum / n_seeds, 2) if turns_sum else None,
            "min": best,
        }
    return out


def main():
    import numpy  # noqa: F401
    variants = list(ds.VARIANTS)
    workers = min(os.cpu_count() or 1, 24)
    by_lang = {}
    t0 = time.time()
    for v in variants:
        strategies = {}
        for strategy in ("random", "info"):
            jobs = [(v, ds.BASE_SEED + s, strategy) for s in range(N_SEEDS)]
            lists = []
            t1 = time.time()
            with ProcessPoolExecutor(max_workers=workers) as ex:
                for v2, games in ex.map(_worker, jobs, chunksize=4):
                    lists.append(games)
            strategies[strategy] = _aggregate(lists, N_SEEDS)
            print(f"  {v}/{strategy}: {len(strategies[strategy])} words "
                  f"in {time.time() - t1:.0f}s", file=sys.stderr)
        # human per-word stats from the collected plays
        human = {}
        if os.path.exists(HUMAN):
            for line in open(HUMAN, encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                try:
                    c = json.loads(line)
                except Exception:
                    continue
                if c.get("lang") != v:
                    continue
                t = (c.get("target_word") or "").strip()
                if not t:
                    continue
                h = human.setdefault(t, {"n": 0, "wins": 0, "sum": 0.0, "n_win": 0})
                h["n"] += 1
                if c.get("won"):
                    h["wins"] += 1
                    h["n_win"] += 1
                    h["sum"] += c.get("guess_count") or 0
            human = {
                t: {"n": h["n"], "wins": h["wins"],
                    "win_rate": round(100.0 * h["wins"] / h["n"], 1),
                    "avg": round(h["sum"] / h["n_win"], 2) if h["n_win"] else None}
                for t, h in human.items()
            }
        by_lang[v] = {"strategies": strategies, "human": human}
        print(f"  {v}: done (human words: {len(human)})", file=sys.stderr)
    data = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "n_seeds": N_SEEDS,
        "strategies": ["random", "info"],
        "by_lang": by_lang,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"saved {OUT} ({os.path.getsize(OUT)/1024:.0f} KB, {len(by_lang)} langs) "
          f"in {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
