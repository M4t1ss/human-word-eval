#!/usr/bin/env python3
"""Play-style analysis: does a player (LLM model, or human) play an
information-gain / clue-coverage strategy, or "follow the clues directly" by
committing to candidate words?

For every session we rebuild the survivor set with the EXACT game feedback
(same engine + same merged valid list as dict_solver), then measure per guess:
  * commit_i  = is guess i still a live candidate before it is played
                (i.e. the player guessed a word consistent with all prior clues
                -> "follow the clues directly").  Measured for turns >= 2.
  * shrink_i  = |S_i| / |S_{i-1}|  (survivor shrinkage; lower = more info gained)
  * distinct  = distinct units in guess 1 / width  (info-gain opener signature)

Aggregated per (model, language) and per (human language):
  n_sessions, n_turns_ge2
  commit_rate  = mean commit over turns >= 2
  probe_rate   = 1 - commit_rate
  fg_distinct  = mean distinct-ratio of guess 1
  shrink12     = geometric mean of shrink over turns 1..2
  win_rate     = for context

Usage:
    python3 analyze_playstyle.py [--out playstyle.json]
"""
import importlib.util
import json, os, sys, time, math, glob
from collections import defaultdict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WB = os.path.normpath(os.path.join(HERE, "..", "wordle-bench"))
sys.path.insert(0, WB)

LLM = os.path.join(HERE, "llm.json")
# All human results files: the live collector (human-results.jsonl) plus the
# archived EMNLP Latvian corpus (human-results-emnlp.jsonl). Both carry full
# guess sequences, so play style can use every recorded human game.
HUMAN_GLOB = os.path.join(HERE, "human-results*.jsonl")


def _load_ds():
    spec = importlib.util.spec_from_file_location("ds", os.path.join(WB, "dict_solver.py"))
    ds = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ds)
    return ds


class Variant:
    def __init__(self, ds, v):
        data = ds.load_variant(v)
        self.v = v
        self.data = data
        self.words = data["words"]
        self.key = data["key"]
        self.n_turns = data["n_turns"]
        self.w2i = {w: i for i, w in enumerate(self.words)}
        Lmax = max(len(k) for k in self.key)
        self.Lmax = Lmax
        u2i = {u: i for i, u in enumerate(sorted({u for k in self.key for u in k}))}
        W = np.zeros((len(self.key), Lmax), dtype=np.int32)
        width = np.zeros(len(self.key), dtype=np.int32)
        for gi, k in enumerate(self.key):
            width[gi] = len(k)
            for i, u in enumerate(k):
                W[gi, i] = u2i[u]
        self.W = W
        self.width = width

    def units_of(self, word):
        return self.key[self.w2i[word]]

    def feedback_code(self, t_units, g_units):
        fb = self.data and _ds_feedback(t_units, g_units)
        return fb

    def survivor_mask(self, t_units, g_units):
        """bool mask over all words: those w with feedback(t, w) == feedback(t, g)."""
        L = len(t_units)
        rows = np.flatnonzero(self.width == L)
        Wc = self.W[rows, :L]
        m = Wc.shape[0]
        t_i = np.array([_ds_u2i(u) for u in t_units], dtype=np.int32) if False else None
        # encode t/g in the same unit-id space as W
        # build a local map for this call is expensive; instead reuse self encoding via word
        # We precompute t_int and g_int from the encoded rows directly:
        return None


# feedback engine (mirror dict_solver.feedback_units) bound at import time
_ds = None


def _ds_feedback(t_units, g_units):
    return _ds.feedback_units(t_units, g_units)


def _ds_u2i(u):
    raise NotImplementedError


def build_variant_tables(v, ds):
    """Return (W, width, word2int_row) where word->row index is used to read
    encoded unit ids; plus a function to get the int-vector of a word."""
    data = ds.load_variant(v)
    key = data["key"]
    words = data["words"]
    Lmax = max(len(k) for k in key)
    u2i = {u: i for i, u in enumerate(sorted({u for k in key for u in k}))}
    W = np.zeros((len(key), Lmax), dtype=np.int32)
    width = np.zeros(len(key), dtype=np.int32)
    for gi, k in enumerate(key):
        width[gi] = len(k)
        for i, u in enumerate(k):
            W[gi, i] = u2i[u]
    row2word = words
    word2row = {w: i for i, w in enumerate(words)}
    n_turns = data["n_turns"]
    # fast-path precomputes for survivor_mask (per-guess replay over 60k+ games):
    #   unitcnt[row, cu] = occurrences of unit cu in word row (int8)
    #   rows_by_L[L]      = word rows of width L
    units = list(u2i.keys())
    # pad with -1 so unit id 0 is not counted in the padding slots
    Wfull = np.full((len(words), Lmax + 1), -1, dtype=np.int32)
    Wfull[:, :Lmax] = W
    unitcnt = np.zeros((len(words), len(units)), dtype=np.int8)
    for cu, u in enumerate(units):
        unitcnt[:, cu] = (Wfull == cu).sum(axis=1)
    rows_by_L = {}
    for L in np.unique(width):
        rows_by_L[int(L)] = np.flatnonzero(width == L)
    return dict(W=W, width=width, row2word=row2word, word2row=word2row,
                n_turns=n_turns, key=key, u2i=u2i, unitcnt=unitcnt,
                rows_by_L=rows_by_L)


def survivor_mask(tbl, t_row, g_row):
    """bool array over all words: the candidate set after guess g_row was played
    against target t_row, i.e. { w : feedback(w, g) == f } where f = feedback(t, g).
    The target is always a member of this set (verified against a brute-force
    reference implementation)."""
    W = tbl["W"]; key = tbl["key"]; u2i = tbl["u2i"]
    t_units = key[t_row]; g_units = key[g_row]; L = len(t_units)
    f = _ds.feedback_units(t_units, g_units)
    rows = tbl["rows_by_L"].get(L)
    if rows is None or len(rows) == 0:
        return np.zeros(W.shape[0], dtype=bool)
    Wc = W[rows, :L]
    g_int = np.array([u2i[u] for u in g_units], dtype=np.int32)
    # condition A: exactly the green positions match the guess
    need_green = np.array([1 if c == 1 else 0 for c in f], dtype=np.int32)
    Wg = (Wc == g_int[None, :]).astype(np.int32)
    condA = (Wg == need_green[None, :]).all(axis=1)
    # condition B: for every unit in the guess, min(occurrences in w, occurrences
    # in the guess) == greens + yellows the game reported for that unit
    from collections import Counter
    unitcnt = tbl["unitcnt"][rows, :]
    condB = np.ones(len(rows), dtype=bool)
    for u, n_g in Counter(g_units).items():
        cu = u2i[u]
        green_u = sum(1 for i in range(L) if f[i] == 1 and g_units[i] == u)
        yellow_u = sum(1 for i in range(L) if f[i] == 2 and g_units[i] == u)
        target_u = green_u + yellow_u
        cnt = unitcnt[:, cu]
        condB &= (np.minimum(cnt, n_g) == target_u)
    mask = np.zeros(W.shape[0], dtype=bool)
    mask[rows] = condA & condB
    return mask


def fb_code(tbl, t_row, g_row):
    key = tbl["key"]
    return _ds.feedback_units(key[t_row], key[g_row])


def analyze_one(tbl, target, guess_words, f_codes=None):
    """Returns dict of per-session metrics, or None if target/guess not in list."""
    w2r = tbl["word2row"]
    if target not in w2r:
        return None
    t_row = w2r[target]
    L = len(tbl["key"][t_row])
    S = np.ones(len(tbl["row2word"]), dtype=bool)   # full valid list
    n = len(S)
    commit_flags = []   # one 0/1 per turn >= 1: did that guess commit to a live candidate
    first_commit = None
    shrink_prod = 1.0
    n_shrink = 0
    fg_distinct = None
    win = False
    for step, g in enumerate(guess_words):
        if g not in w2r:
            continue
        g_row = w2r[g]
        if step >= 1:
            c = 1 if S[g_row] else 0
            commit_flags.append(c)
            if c and first_commit is None:
                first_commit = step
        if step == 0:
            units = tbl["key"][g_row]
            fg_distinct = len(set(units)) / L
        f = _ds.feedback_units(tbl["key"][t_row], tbl["key"][g_row])
        newS = S & survivor_mask(tbl, t_row, g_row)
        if int(S.sum()) > 0 and n_shrink < 2:
            shrink_prod *= max(int(newS.sum()), 1) / max(int(S.sum()), 1)
            n_shrink += 1
        S = newS
        if tbl["key"][g_row] == tbl["key"][t_row]:
            win = True
            break
    out = dict(n_guesses=len(guess_words), win=win, commit_flags=commit_flags,
               first_commit=first_commit)
    if fg_distinct is not None:
        out["fg_distinct"] = fg_distinct
    if commit_flags:
        out["commit_rate"] = sum(commit_flags) / len(commit_flags)
        out["probe_rate"] = 1.0 - out["commit_rate"]
    if n_shrink:
        out["shrink12"] = shrink_prod ** (1.0 / n_shrink)
    return out


def _commit_shape(flags):
    """late-third commit rate minus early-third commit rate for one session's
    turns >= 2. Positive -> commits more as the game goes on (narrowing strategy);
    negative -> commits early and keeps guessing blind words (flailing)."""
    f = [x for x in flags if x is not None]
    if len(f) < 3:
        return None
    third = max(1, len(f) // 3)
    early = sum(f[:third]) / third
    late = sum(f[-third:]) / third
    return late - early


def _agg(groups):
    """groups: list of per-session metric dicts -> aggregate."""
    n = len(groups)
    if not n:
        return None
    commits = [g["commit_rate"] for g in groups if "commit_rate" in g]
    fgd = [g["fg_distinct"] for g in groups if "fg_distinct" in g]
    sh = [g["shrink12"] for g in groups if "shrink12" in g]
    wins = [g["win"] for g in groups]
    shapes = [x for x in (_commit_shape(g.get("commit_flags")) for g in groups) if x is not None]
    firsts = [g["first_commit"] for g in groups if g.get("first_commit") is not None]
    commit_by_turn = []
    maxt = max((len(g.get("commit_flags") or []) for g in groups), default=0)
    for t in range(maxt):
        vals = [g["commit_flags"][t] for g in groups if g.get("commit_flags") and len(g["commit_flags"]) > t]
        commit_by_turn.append(round(100.0 * sum(vals) / len(vals), 1) if vals else None)
    # early commitment (turns 2-3) vs late commitment (last two turns):
    #   clue-followers commit early AND late; info-gain fronts commit only late
    #   (probe first); flailers commit neither.
    ct = [x for x in commit_by_turn if x is not None]
    early = round(sum(ct[:2]) / len(ct[:2]), 1) if len(ct) >= 2 else (ct[0] if ct else None)
    late = round(sum(ct[-2:]) / len(ct[-2:]), 1) if len(ct) >= 2 else (ct[0] if ct else None)
    res = dict(
        n_sessions=n,
        win_rate=round(100.0 * sum(wins) / n, 1),
        commit_rate=round(100.0 * (sum(commits) / len(commits)), 1) if commits else None,
        probe_rate=round(100.0 * (1.0 - (sum(commits) / len(commits))), 1) if commits else None,
        early_commit=early,
        late_commit=late,
        fg_distinct=round(sum(fgd) / len(fgd), 3) if fgd else None,
        shrink12=round(math.exp(sum(math.log(max(x, 1e-6)) for x in sh) / len(sh)), 3) if sh else None,
        first_commit=round(sum(firsts) / len(firsts), 2) if firsts else None,
        commit_by_turn=commit_by_turn,
    )
    if early is None:
        res["label"] = "n/a"
    elif early >= 55:
        res["label"] = "follows clues"
    elif late is not None and late >= 55:
        res["label"] = "info-gain front"
    elif early <= 25 and (late is not None and late <= 35):
        res["label"] = "flails"
    else:
        res["label"] = "mixed"
    return res


def main():
    global _ds
    _ds = _load_ds()
    t0 = time.time()
    tbl_cache = {}

    def tbl(v):
        if v not in tbl_cache:
            tbl_cache[v] = build_variant_tables(v, _ds)
        return tbl_cache[v]

    llm = json.load(open(LLM, encoding="utf-8"))
    games = llm["games"]
    model_name = {m["key"]: m["name"] for m in llm["models"]}

    # ---- LLM: per (model, lang) and per model (overall) and per lang ----
    llm_groups = defaultdict(list)   # (model, lang) -> [session metrics]
    llm_model = defaultdict(list)
    llm_lang = defaultdict(list)
    n_analyzed = 0
    n_missing = 0
    for lang, words in games.items():
        if lang == "wordle_ja":   # retired 5-kana variant; 4-mora (wordle_jam) only
            continue
        T = tbl(lang)
        for word, entry in words.items():
            for mkey, play in entry["p"].items():
                guesses = [g for g, _cols in play[0]]
                r = analyze_one(T, word, guesses)
                if r is None:
                    n_missing += 1
                    continue
                n_analyzed += 1
                llm_groups[(mkey, lang)].append(r)
                llm_model[mkey].append(r)
                llm_lang[lang].append(r)
    print(f"LLM: analyzed {n_analyzed} sessions ({n_missing} missing target/guess) in {time.time()-t0:.0f}s",
          file=sys.stderr)

    out_llm_by_model_lang = {}
    for (mkey, lang), gs in llm_groups.items():
        out_llm_by_model_lang[f"{mkey}|{lang}"] = _agg(gs)
    out_llm_by_model = {mkey: _agg(gs) for mkey, gs in llm_model.items()}
    out_llm_by_lang = {lang: _agg(gs) for lang, gs in llm_lang.items()}

    # ---- Human (live, has guesses) ----
    hum_groups = defaultdict(list)   # lang -> [metrics]
    h_analyzed = 0
    h_skipped = 0
    for path in sorted(glob.glob(HUMAN_GLOB)):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            lang = d.get("lang")
            if lang == "wordle_ja":   # retired 5-kana variant; 4-mora only
                continue
            guesses = d.get("guesses") or []
            target = d.get("target_word")
            if not guesses or not target:
                h_skipped += 1
                continue
            T = tbl(lang)
            r = analyze_one(T, target, guesses)
            if r is None:
                h_skipped += 1
                continue
            h_analyzed += 1
            hum_groups[lang].append(dict(r, win=bool(d.get("won"))))
    print(f"Human: analyzed {h_analyzed} sessions ({h_skipped} skipped/undecodable)", file=sys.stderr)
    out_human_by_lang = {lang: _agg(gs) for lang, gs in hum_groups.items()}

    result = dict(
        generated=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        n_llm_sessions=n_analyzed,
        n_human_sessions=h_analyzed,
        llm_by_model_lang=out_llm_by_model_lang,
        llm_by_model=out_llm_by_model,
        llm_by_lang=out_llm_by_lang,
        human_by_lang=out_human_by_lang,
        model_name=model_name,
    )
    dest = os.path.join(HERE, "playstyle.json")
    json.dump(result, open(dest, "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved -> {dest} ({time.time()-t0:.0f}s total)", file=sys.stderr)

    # console summary
    disp = {"wordle": "EN", "wordle_de": "DE", "wordle_es": "ES", "wordle_et": "ET",
            "wordle_fr": "FR", "wordle_jam": "JA(4mo)", "wordle_ja": "JA(5ka)",
            "wordle_lt": "LT", "wordle_lv": "LV", "wordle_pt": "PT"}
    print("\nLLM by model (overall):")
    for mkey, a in sorted(out_llm_by_model.items(), key=lambda kv: -(kv[1]["commit_rate"] or 0)):
        print(f"  {model_name.get(mkey, mkey):22s} commit={a['commit_rate']}%  "
              f"probe={a['probe_rate']}%  fg_dist={a['fg_distinct']}  shrink12={a['shrink12']}  "
              f"win={a['win_rate']}%  n={a['n_sessions']}  [{a['label']}]")
    print("\nHuman by language:")
    for lang, a in sorted(out_human_by_lang.items(), key=lambda kv: -kv[1]["n_sessions"]):
        print(f"  {disp.get(lang, lang):10s} commit={a['commit_rate']}%  probe={a['probe_rate']}%  "
              f"fg_dist={a['fg_distinct']}  shrink12={a['shrink12']}  win={a['win_rate']}%  "
              f"n={a['n_sessions']}  [{a['label']}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
