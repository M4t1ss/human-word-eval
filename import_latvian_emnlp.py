#!/usr/bin/env python3
"""Import the Latvian Vārdulis human-play corpus from the EMNLP paper repo.

Source: emnlp-paper/data/latvian-human-results/<word>.txt
  - one file per target word (150 files = the game's full wordle_lv target set)
  - each line = one human game: comma-separated guesses (1-6, empty fields
    possible); the game is won iff the LAST guess equals the target
    (case-insensitive). This is exactly the convention the paper's own
    experiments/evaluate_human_consistency.py uses.

Output: human-results-emnlp.jsonl in this repo (deterministic; safe to
re-run — the file is rewritten from scratch). The leaderboard builder
(human-leaderboard.html) reads human-results*.jsonl, so these archived
plays show up alongside live collector results, tagged with their source.

Usage:
    python3 import_latvian_emnlp.py [path-to-emnlp-paper-dir]
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "human-results-emnlp.jsonl"


def load_tier_map():
    """word -> difficulty tier, from the game's current wordle_lv target lists."""
    gd = json.loads((HERE / "game-data.json").read_text(encoding="utf-8"))
    lv = gd["languages"]["wordle_lv"]
    m = {}
    for tier, words in lv["target_words"].items():
        for w in words:
            m[w] = tier
    return m


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "emnlp-paper"
    data_dir = src / "data" / "latvian-human-results"
    if not data_dir.is_dir():
        print(f"error: {data_dir} not found", file=sys.stderr)
        return 1

    tier_map = load_tier_map()
    rows = []
    skipped_words = 0
    for fp in sorted(data_dir.glob("*.txt")):
        target = fp.stem
        tier = tier_map.get(target)
        if tier is None:
            # word not in the game's current target set (shouldn't happen)
            skipped_words += 1
            tier = "medium"
        for line in fp.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            guesses = [g for g in line.split(",") if g != ""]
            if not guesses:
                continue
            won = guesses[-1].upper() == target.upper()
            rows.append({
                "lang": "wordle_lv",
                "lang_name": "Latvian",
                "difficulty": tier,
                "target_word": target,
                "guess_count": len(guesses),
                "guesses": [g.lower() for g in guesses],  # raw file is uppercase; game lists are lowercase
                "won": won,
                "source": "emnlp",  # Vārdulis corpus via the EMNLP paper
            })

    with open(OUT, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    wins = sum(1 for r in rows if r["won"])
    print(f"wrote {OUT}: {len(rows):,} games across {len(set(r['target_word'] for r in rows))} words "
          f"(wins {wins:,} = {100 * wins / len(rows):.2f}%; "
          f"avg {sum(r['guess_count'] for r in rows) / len(rows):.2f} guesses)")
    if skipped_words:
        print(f"warning: {skipped_words} words not in game target set (defaulted to medium)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
