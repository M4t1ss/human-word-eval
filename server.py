#!/usr/bin/env python3
"""Human word game server — serves the multilingual game and records human play data."""

import json
import os
import random
import sys
import datetime
from http.server import HTTPServer, SimpleHTTPRequestHandler, ThreadingHTTPServer
import urllib.parse
import threading
import csv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "game-data.json")
LOG_FILE = os.path.join(BASE_DIR, "human-results.jsonl")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

# Load game data
with open(DATA_FILE, "r") as f:
    GAME_DATA = json.load(f)

# Only ship target words to browser (not the huge valid word list)
BROWSER_LANGS = {}
for lang, data in GAME_DATA["languages"].items():
    BROWSER_LANGS[lang] = {
        "name": data["name"],
        "code": data["code"],
        "flag": data["flag"],
        "target_counts": {
            "high": len(data["target_words"]["high"]),
            "medium": len(data["target_words"]["medium"]),
            "low": len(data["target_words"]["low"]),
        }
    }

# In-memory active games: session_id -> {target_word, valid_words, difficulty, lang, guess_count, history, active}
ACTIVE_GAMES = {}
GAME_LOCK = threading.Lock()

def log_result(result):
    """Append result to JSONL log file."""
    result["logged_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(f"[LOG] Game result: {result['lang']} / {result['difficulty']} / {'WIN' if result['won'] else 'LOSS'} / {result['guess_count']} guesses / target={result['target_word']}")

def get_word_length(lang):
    """Get expected word length for a language (wordle_jam: 4 in MORA)."""
    if lang == "wordle_jam":
        return 4
    return 5

_JAM_SMALL0 = set("ぁぃぅぇぉゎっ")
_JAM_DEP = set("ゃゅょ")
# Dedicated small keys on the jam keyboard (mirror of the browser
# JAM_SMALL_KEY): base kana OR the explicit small are both accepted
# input; only the same-size form counts as the correct form in
# coloring.
_JAM_SMALL_KEY = set("ゃゅょっ")
# yoon ambiguity for the base-kana keyboard: しゃ is typed し+や and can be a
# yoon or two morae. Yoons are only possible before a full や/ゆ/よ and NOT
# right after a vowel/wa/wo/n (あや = あ+や, やよい = や+よ, やわ/よい/やん),
# which keeps independent 1-mora ya/yu/yo words typeable.
_JAM_YOON_PAIR = set("やゆよ")
_JAM_YOON_BLOCK = set("あいうえおわをんゝゞ")

# A handful of base tap strings stay ambiguous after the count rule (two yoon
# candidates; the count picks the wrong pair). Pinned from the reference
# segmentation of the word list; no tap string maps to two readings.
# 13 from the 5-mora list + 4 that the finalized 4-mora list (36,850 words)
# surfaced - each of those big-key inputs is unique in the list.
_JAM_TAP_TILES = {
    "\u3057\u3088\u3046\u3057\u3084": ["\u3057", "\u3088", "\u3046", "\u3057\u3084"],
    "\u3057\u3084\u304f\u3057\u3088": ["\u3057", "\u3084", "\u304f", "\u3057\u3088"],
    "\u308a\u3088\u3046\u3057\u3084": ["\u308a", "\u3088", "\u3046", "\u3057\u3084"],
    "\u304f\u3084\u304f\u3057\u3088": ["\u304f", "\u3084", "\u304f", "\u3057\u3088"],
    "\u3057\u3088\u3046\u3057\u3088": ["\u3057", "\u3088", "\u3046", "\u3057\u3088"],
    "\u3072\u3088\u3046\u3057\u3084": ["\u3072", "\u3088", "\u3046", "\u3057\u3084"],
    "\u3044\u306c\u3084\u3057\u3084": ["\u3044", "\u306c", "\u3084", "\u3057\u3084"],
    "\u3075\u3084\u3057\u3088\u3046": ["\u3075", "\u3084", "\u3057\u3088", "\u3046"],
    "\u3053\u3088\u3046\u3057\u3084": ["\u3053", "\u3088", "\u3046", "\u3057\u3084"],
    "\u3055\u3088\u304d\u3088\u304f": ["\u3055", "\u3088", "\u304d\u3088", "\u304f"],
    "\u3078\u3084\u3057\u3088\u304f": ["\u3078", "\u3084", "\u3057\u3088", "\u304f"],
    "\u307b\u3088\u3046\u3057\u3088": ["\u307b", "\u3088", "\u3046", "\u3057\u3088"],
    "\u307b\u3086\u3046\u3057\u3084": ["\u307b", "\u3086", "\u3046", "\u3057\u3084"],
    # The 4 big-key taps the count rule misreads on the finalized 4-mora list:
    "\u3050\u3084\u30fc\u3057\u3086": ["\u3050", "\u3084", "\u30fc", "\u3057\u3085"],
    "\u3075\u3084\u3058\u3088\u3046": ["\u3075", "\u3084", "\u3058\u3087", "\u3046"],
    "\u3055\u3063\u304d\u3088\u304f\u3084": ["\u3055", "\u3063\u304d\u3087", "\u304f", "\u3084"],
    "\u307b\u3088\u3046\u3058\u3088": ["\u307b", "\u3088", "\u3046", "\u3058\u3087"],
}
# wordle_jam keyboard folding: one key per base kana; voiced/semi-voiced
# forms and the sokuon/tsu ambiguity are matched in the evaluator instead.
_JAM_CANONICAL = {
    "ぁ": "あ", "ぃ": "い", "ぅ": "う", "ぇ": "え", "ぉ": "お",
    "ゃ": "や", "ゅ": "ゆ", "ょ": "よ", "ゎ": "わ", "っ": "つ",
    "ば": "は", "ぱ": "は", "び": "ひ", "ぴ": "ひ", "ぶ": "ふ", "ぷ": "ふ",
    "べ": "へ", "ぺ": "へ", "ぼ": "ほ", "ぽ": "ほ",
    "が": "か", "ぎ": "き", "ぐ": "く", "げ": "け", "ご": "こ",
    "ざ": "さ", "じ": "し", "ず": "す", "ぜ": "せ", "ぞ": "そ",
    "だ": "た", "ぢ": "ち", "づ": "つ", "で": "て", "ど": "と",
}

def _jam_tile_key(t):
    return "".join(_JAM_CANONICAL.get(c, c) for c in t)

def _jam_base_form(w):
    """wordle_jam base form: the full JA_CANONICAL fold (mirrors the
    browser's jamBaseForm). The keyboard has one key per base kana
    (は covers は/ば/ぱ) and one tsu key, so validity + winning compare
    this form: かんはって counts as がんばって."""
    return "".join(_JAM_CANONICAL.get(c, c) for c in w)

def _jam_match(g, t):
    # Green-capable match: SAME tile size (length) + same sound (the
    # voicing fold still applies). A standalone ya never greens a
    # 2-kana yoon tile; a standalone tsu never greens a sokuon tile.
    if len(g) != len(t):
        return False
    if g == t:
        return True
    return _jam_tile_key(g) == _jam_tile_key(t)

def _jam_match_any(g, t):
    # Yellow phase: green-capable match, plus "sound containment" - the
    # sound of a 1-kana tile occurring inside a 2-kana combined tile
    # (ya in shi-ya, shi in shi-ya, sokuon in sokuon+pi, tsu in
    # sokuon+te): the sound is in the word, just not as a same-size
    # standalone mora, so the tile is yellow, never green, never grey.
    if len(g) == len(t):
        return _jam_match(g, t)
    if len(g) == 1 and len(t) == 2:
        gk = _JAM_CANONICAL.get(g, g)
        return any(_JAM_CANONICAL.get(c, c) == gk for c in t)
    return False

def _mora_tiles_raw(word, glue):
    """Tiling with an explicit sokuon reading (mirrors the browser jaTileRaw)."""
    tiles, i, n = [], 0, len(word)
    while i < n:
        c = word[i]
        nxt = word[i + 1] if i + 1 < n else ""
        if c in _JAM_DEP and tiles:
            tiles[-1] += c; i += 1
        elif c == "っ":
            if nxt and nxt not in _JAM_SMALL0 and nxt != "ー":
                if glue:
                    tiles.append(c + nxt); i += 2   # real sokuon
                else:
                    tiles.append("つ"); i += 1      # plain full tsu
            else:
                tiles.append(c); i += 1             # trailing: pending
        elif c in ("ぁ", "ぃ", "ぅ", "ぇ", "ぉ", "ゎ") and nxt in _JAM_DEP and tiles:
            tiles.append(c + nxt); i += 2
        elif c in ("ぁ", "ぃ", "ぅ", "ぇ", "ぉ", "ゎ") and tiles:
            tiles[-1] += c; i += 1
        else:
            tiles.append(c); i += 1
    return tiles


def _mora_tiles(word):
    """Decompose a hiragana word into mora tiles (mirrors wordle_jam/utils/
    mora.py for list words, plus the browser's count-aware resolution for
    TYPED strings: the single tsu key emits a sokuon — a real sokuon (って)
    or a plain full つ (つうこく) — and base kana + full や/ゆ/よ can be a
    yoon (きよ) or two morae (き よ). The board is exactly 4 tiles, so the
    count decides: glue exactly T-4 pairs (sokuon before yoon, first ones
    first) to reach 4; a trailing っ stays pending. The 13 taps with two
    yoon candidates are pinned in _JAM_TAP_TILES (the count picks the wrong
    pair there; 13 from the 5-mora list + 4 from the finalized 4-mora list)."""
    if word in _JAM_TAP_TILES:
        return list(_JAM_TAP_TILES[word])
    dec = sum(1 for i in range(len(word) - 1)
              if word[i] == "っ" and word[i + 1] not in _JAM_SMALL0 and word[i + 1] != "ー")
    ydec = sum(1 for i in range(len(word) - 1)
               if word[i + 1] in _JAM_YOON_PAIR and word[i] not in _JAM_SMALL0
               and word[i] not in _JAM_DEP and word[i] not in _JAM_YOON_BLOCK
               and word[i] not in "っー")
    if dec == 0 and ydec == 0:
        return _mora_tiles_raw(word, True)
    G = len(_mora_tiles_raw(word, False)) - 4
    # G == 0: standalone reading fills exactly 4 tiles -> glue nothing.
    if G < 0 or G > dec + ydec:
        return _mora_tiles_raw(word, True)
    # ONE shared glue budget: sokuon pairs are preferred (they are always
    # real geminations in list words), then yoon pairs, first ones first.
    gs_cap = min(dec, G)
    gy_cap = min(ydec, G - gs_cap)
    tiles, i, n, gs, gy = [], 0, len(word), 0, 0
    while i < n:
        c = word[i]
        nxt = word[i + 1] if i + 1 < n else ""
        if c in _JAM_DEP and tiles:
            tiles[-1] += c; i += 1
        elif c == "っ":
            if nxt and nxt not in _JAM_SMALL0 and nxt != "ー":
                if gs < gs_cap:
                    # っXY with Y a yoon char (っきよ -> っきょ): the sokuon and
                    # the yoon share X, so a plain っX glue would orphan Y and
                    # leave 5 tiles. Use the 3-char composite when (and only
                    # when) the plain glue cannot still complete the budget.
                    y_at = word[i + 2] if i + 2 < n else ""
                    plain_ok = (G - 1) <= (dec - 1) + (ydec - 1)
                    if (y_at in _JAM_YOON_PAIR and gy < gy_cap and not plain_ok
                            and (G - 2) <= (dec - 1) + (ydec - 1)):
                        tiles.append(c + nxt + y_at); i += 3; gs += 1; gy += 1
                    else:
                        tiles.append(c + nxt); i += 2; gs += 1
                else:
                    tiles.append("つ"); i += 1
            else:
                tiles.append(c); i += 1
        elif c in ("ぁ", "ぃ", "ぅ", "ぇ", "ぉ", "ゎ") and nxt in _JAM_DEP and tiles:
            tiles.append(c + nxt); i += 2
        elif c in ("ぁ", "ぃ", "ぅ", "ぇ", "ぉ", "ゎ") and tiles:
            tiles[-1] += c; i += 1
        else:
            is_yoo = (nxt in _JAM_YOON_PAIR and nxt not in _JAM_SMALL0
                      and c not in _JAM_YOON_BLOCK and c != "っ" and nxt != "ー")
            if is_yoo and gy < gy_cap:
                tiles.append(c + nxt); i += 2; gy += 1
            else:
                tiles.append(c); i += 1
    return tiles

def _count_mora(word):
    m = 0
    for ch in word:
        if ch in _JAM_SMALL0 or ch in _JAM_DEP:
            continue
        elif ch == "ー":
            m += 1
        elif "ぁ" <= ch <= "ん":
            m += 1
        elif ch in "ゝゞ":
            m += 1
    return m

def _kana_only(word):
    return all("ぁ" <= c <= "ん" or c == "ー" for c in word)

def evaluate_guess(guess, target, valid_words, lang):
    """Evaluate a guess against the target word. Returns (colors, valid, result)."""
    guess = guess.lower().strip()
    target = target.lower()

    # Check valid word. wordle_jam keys are FOLDED base forms (one key per
    # base kana + one tsu key), so validity is checked in that space —
    # かんはって passes because its base form (がんばって's) is in the list.
    if lang == "wordle_jam":
        if _jam_base_form(guess) not in valid_words:
            return None, False, "NOT_VALID_WORD"
    elif guess not in valid_words:
        return None, False, "NOT_VALID_WORD"

    if lang == "wordle_jam":
        # 4-mora game: the base-kana keyboard can only spell the FOLDED
        # base form of a word (one key per base kana, one tsu key), so
        # validity also accepts it — かんはって counts as がんばって.
        # Win is on the same base form. Compare whole mora tiles.
        if not _kana_only(guess) or len(_mora_tiles(guess)) != 4:
            return None, False, "INVALID_WORD_LENGTH"
        g_tiles = _mora_tiles(guess)
        t_tiles = _mora_tiles(target)
        t_copy = list(t_tiles)
        colors = [0] * len(t_tiles)
        for i in range(len(t_tiles)):
            if i < len(g_tiles) and _jam_match(g_tiles[i], t_copy[i]):
                colors[i] = 2  # green
                t_copy[i] = None
        for i in range(len(t_tiles)):
            if colors[i] != 0 or i >= len(g_tiles):
                continue
            for j, tt in enumerate(t_copy):
                if tt is not None and _jam_match_any(g_tiles[i], tt):
                    colors[i] = 1  # yellow
                    t_copy[j] = None
                    break
        won = all(c == 2 for c in colors) and _jam_base_form(guess) == _jam_base_form(target)
        return colors, True, won

    expected_len = get_word_length(lang)
    # For Japanese, check character count
    if lang == "wordle_ja":
        if len(guess) != 5:  # 5 katakana characters
            return None, False, "INVALID_WORD_LENGTH"
    else:
        if len(guess) != expected_len:
            return None, False, "INVALID_WORD_LENGTH"
    
    # Evaluate colors
    colors = []
    target_list = list(target)
    guess_list = list(guess)
    
    # First pass: greens
    colors = [0] * len(guess_list)  # 0=grey, 1=yellow, 2=green
    target_remaining = list(target_list)
    
    for i, g in enumerate(guess_list):
        if g == target_remaining[i]:
            colors[i] = 2  # green
            target_remaining[i] = None
    
    # Second pass: yellows
    for i, g in enumerate(guess_list):
        if colors[i] == 0 and g in target_remaining:
            colors[i] = 1  # yellow
            target_remaining[target_remaining.index(g)] = None
    
    won = all(c == 2 for c in colors)
    return colors, True, won

class WordleHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self.base_dir = BASE_DIR
        super().__init__(*args, directory=BASE_DIR, **kwargs)
    
    def do_OPTIONS(self):
        """Handle CORS preflight requests from cloudflared tunnel."""
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "86400")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        
        if parsed.path == "/":
            self.serve_index()
        elif parsed.path == "/api/languages":
            self.respond_json(BROWSER_LANGS)
        elif parsed.path == "/api/log-stats":
            self.serve_log_stats()
        else:
            # Serve static files
            super().do_GET()
    
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8")
        
        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self.send_error(400, "Invalid JSON")
            return
        
        if parsed.path == '/api/log-result':
            log_result(data)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'status': 'ok'}).encode())
            return
        elif parsed.path == '/api/start-game':
            self.handle_start_game(data)
        elif parsed.path == "/api/guess":
            self.handle_guess(data)
        elif parsed.path == "/api/check-word":
            self.handle_check_word(data)
        else:
            self.send_error(404)
    
    def handle_start_game(self, data):
        lang = data.get("lang")
        difficulty = data.get("difficulty", "random")
        
        if lang not in GAME_DATA["languages"]:
            self.respond_json({"error": "Invalid language"}, 400)
            return
        
        lang_data = GAME_DATA["languages"][lang]
        target_pool = {}
        if difficulty == "random":
            target_pool = lang_data["target_words"]["high"] + lang_data["target_words"]["medium"] + lang_data["target_words"]["low"]
        else:
            target_pool = lang_data["target_words"].get(difficulty, [])
        
        if not target_pool:
            self.respond_json({"error": "No words available"}, 400)
            return
        
        target_word = random.choice(target_pool)
        
        # For comparison, normalize target to lowercase for matching
        # but keep original case for display
        game = {
            "lang": lang,
            "lang_name": lang_data["name"],
            "difficulty": difficulty,
            "target_word": target_word,
            "valid_words": (
                # wordle_jam: FOLDED base forms (mirrors the browser's
                # validSet — one key per base kana + one tsu key), so the
                # keyboard's base spelling of a word counts as valid.
                set(_jam_base_form(w.lower()) for w in lang_data["valid_words"])
                if lang == "wordle_jam"
                else set(w.lower() for w in lang_data["valid_words"])
            ),
            "guess_count": 0,
            "history": [],
            "max_guesses": 8 if lang == "wordle_jam" else 6,
            "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "won": None,
        }
        
        # Generate session ID
        import hashlib
        session_id = hashlib.sha256(f"{target_word}{game['started_at']}{random.random()}".encode()).hexdigest()[:16]
        
        with GAME_LOCK:
            ACTIVE_GAMES[session_id] = game
        
        self.respond_json({
            "session_id": session_id,
            "lang_name": lang_data["name"],
            "difficulty": difficulty,
            "max_guesses": game["max_guesses"],
            "guess_count": 0,
        })
    
    def handle_guess(self, data):
        session_id = data.get("session_id")
        guess = data.get("guess", "").strip()
        
        with GAME_LOCK:
            game = ACTIVE_GAMES.get(session_id)
            if not game:
                self.respond_json({"error": "Game not found"}, 404)
                return
            
            if game.get("won") is not None:
                self.respond_json({"error": "Game already finished"}, 400)
                return
        
        lang = game["lang"]
        colors, valid, result = evaluate_guess(guess, game["target_word"], game["valid_words"], lang)
        
        with GAME_LOCK:
            if valid:
                game["guess_count"] += 1
                game["history"].append({
                    "guess": guess,
                    "colors": colors,
                    "guess_num": game["guess_count"],
                })
                
                if result is True:  # Won!
                    game["won"] = True
                    game["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    
                    # Log result
                    log_result({
                        "lang": lang,
                        "lang_name": game["lang_name"],
                        "difficulty": game["difficulty"],
                        "target_word": game["target_word"],
                        "guess_count": game["guess_count"],
                        "won": True,
                        "guesses": [h["guess"] for h in game["history"]],
                        "session_id": session_id,
                        "started_at": game["started_at"],
                    })
                    
                    self.respond_json({
                        "colors": colors,
                        "won": True,
                        "guess_count": game["guess_count"],
                        "finished": True,
                        "message": f"🎉 Correct! {game['target_word']} in {game['guess_count']} guesses!",
                    })
                
                elif game["guess_count"] >= game["max_guesses"]:
                    game["won"] = False
                    game["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    
                    # Log result
                    log_result({
                        "lang": lang,
                        "lang_name": game["lang_name"],
                        "difficulty": game["difficulty"],
                        "target_word": game["target_word"],
                        "guess_count": game["guess_count"],
                        "won": False,
                        "guesses": [h["guess"] for h in game["history"]],
                        "session_id": session_id,
                        "started_at": game["started_at"],
                    })
                    
                    self.respond_json({
                        "colors": colors,
                        "won": False,
                        "guess_count": game["guess_count"],
                        "finished": True,
                        "target_word": game["target_word"],
                        "message": f"Game over! The word was: {game['target_word']}",
                    })
                
                else:
                    self.respond_json({
                        "colors": colors,
                        "won": False,
                        "guess_count": game["guess_count"],
                        "finished": False,
                    })
            else:
                # Invalid guess
                self.respond_json({
                        "error": result,
                        "message": result == "NOT_VALID_WORD" and "Word not in dictionary" or "Wrong word length",
                }, 400)
    
    def handle_check_word(self, data):
        """Check if a word is valid for the current game language (for autocomplete/validation)."""
        lang = data.get("lang")
        word = data.get("word", "").lower().strip()
        
        if lang not in GAME_DATA["languages"]:
            self.respond_json({"valid": False}, 400)
            return
        
        valid_words = GAME_DATA["languages"][lang]["valid_words"]
        if lang == "wordle_jam":
            # base-kana keyboard: the word's folded base form counts
            valid = _jam_base_form(word) in {_jam_base_form(w) for w in valid_words}
        else:
            valid = word in valid_words
        self.respond_json({"valid": valid})
    
    def serve_index(self):
        with open(os.path.join(TEMPLATES_DIR, "index.html"), "r", encoding="utf-8") as f:
            html = f.read()
        
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))
    
    def serve_log_stats(self):
        stats = {"total_games": 0, "by_lang": {}, "by_difficulty": {}, "win_rates": {}}
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    game = json.loads(line)
                    stats["total_games"] += 1
                    
                    lang = game.get("lang", "unknown")
                    stats["by_lang"][lang] = stats["by_lang"].get(lang, 0) + 1
                    
                    diff = game.get("difficulty", "unknown")
                    if diff not in stats["by_difficulty"]:
                        stats["by_difficulty"][diff] = {"played": 0, "won": 0}
                    stats["by_difficulty"][diff]["played"] += 1
                    if game.get("won"):
                        stats["by_difficulty"][diff]["won"] += 1
                    
                    if lang not in stats["win_rates"]:
                        stats["win_rates"][lang] = {"played": 0, "won": 0}
                    stats["win_rates"][lang]["played"] += 1
                    if game.get("won"):
                        stats["win_rates"][lang]["won"] += 1
        except FileNotFoundError:
            pass
        
        # Calculate percentages
        for diff in stats["by_difficulty"]:
            d = stats["by_difficulty"][diff]
            d["win_rate"] = round(d["won"] / d["played"] * 100, 1) if d["played"] > 0 else 0
        
        for lang in stats["win_rates"]:
            w = stats["win_rates"][lang]
            w["win_rate"] = round(w["won"] / w["played"] * 100, 1) if w["played"] > 0 else 0
        
        self.respond_json(stats)
    
    def respond_json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    
    def log_message(self, format, *args):
        """Suppress default logging for static files."""
        pass

def main():
    port = int(os.environ.get("WORDLE_PORT", 8765))
    
    # Create templates dir
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    
    server = ThreadingHTTPServer(("0.0.0.0", port), WordleHandler)
    server.socket.setsockopt(__import__("socket").SOL_SOCKET, __import__("socket").SO_REUSEADDR, 1)
    print(f"🎮 Human Wordle Server running on http://localhost:{port}")
    print(f"   Log file: {LOG_FILE}")
    print(f"   Data: {len(GAME_DATA['languages'])} languages, {sum(len(d['valid_words']) for d in GAME_DATA['languages'].values())} valid words total")
    print(f"   Press Ctrl+C to stop")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.shutdown()

if __name__ == "__main__":
    main()