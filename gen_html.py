#!/usr/bin/env python3
"""Sync data files from the game page.

The canonical word data lives INLINED in `templates/index.html`
(`const GAME_DATA = {...}`) — that page is the polished base version of
the game (theme picker, collapsible language selector, per-language
keyboards). This script extracts that data and keeps the surrounding
artifacts in sync:

  game-data.json     — {"languages": GAME_DATA}, used by server.py
                       (serves /api/languages and runs the game server)
  embedded_data.json — flat {lang: {...}} (no word_length)
  index.html         — copy of templates/index.html for static hosting
                       (GitHub Pages entry point)

Usage:
    python3 gen_html.py

The LLM replay + leaderboard features are plain static assets
(llm-replay.js, leaderboard.html, llm.json) already wired into the
template, so nothing else needs regenerating for them.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "templates", "index.html")


def extract_game_data(html):
    m = re.search(r"<script>(.*)</script>", html, re.S)
    if not m:
        raise SystemExit("no <script> block found in template")
    js = m.group(1)
    marker = "const GAME_DATA = "
    idx = js.index(marker)
    start = js.index("{", idx)
    depth = 0
    i = start
    while i < len(js):
        if js[i] == "{":
            depth += 1
        elif js[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    return json.loads(js[start:i + 1])


def main():
    html = open(TPL, encoding="utf-8").read()
    game_data = extract_game_data(html)

    with open(os.path.join(HERE, "game-data.json"), "w", encoding="utf-8") as f:
        json.dump({"languages": game_data}, f, ensure_ascii=False)

    flat = {
        k: {kk: vv for kk, vv in v.items() if kk != "word_length"}
        for k, v in game_data.items()
    }
    with open(os.path.join(HERE, "embedded_data.json"), "w", encoding="utf-8") as f:
        json.dump(flat, f, ensure_ascii=False)

    with open(os.path.join(HERE, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    for k, v in game_data.items():
        n_target = sum(len(x) for x in v["target_words"].values())
        print(f"  {k:10s} valid={len(v['valid_words']):6d} targets={n_target:3d} wl={v.get('word_length')}")
    print("Synced game-data.json, embedded_data.json, index.html from templates/index.html")


if __name__ == "__main__":
    main()
