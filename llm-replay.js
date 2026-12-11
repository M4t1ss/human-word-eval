/* LLMReplay — animated replay of how each LLM played the word the human just played.
 * Loads llm.json + llm-rejects.json (served statically) and renders one mini-board per model.
 *
 * llm.json shape (relevant parts):
 *   models: [{key,name,params,...}]
 *   games:  { [lang]: { [wordLower]: { t: tier, p: { [modelKey]: [turns, result, guessCount] } } } }
 *     where turns = [[guessStr, [c0,c1,c2,c3,c4]], ...]  (colors: green|yellow|grey)
 *   stats:  { overall:{...}, by_lang:{...}, by_tier:{...} }
 *
 * llm-rejects.json (optional — the replay works without it):
 *   { [lang]: { [wordLower]: { [modelKey]: [[guessOrNull, reasonCode, turnIdx], ...] } } }
 *     reasonCode: 0=not a valid word, 1=wrong length, 2=format/parse error.
 *     turnIdx = number of valid turns already completed when the rejection happened,
 *     so rejections interleave chronologically with the played rows.
 */
(function (global) {
  'use strict';

  var LLM = null;
  var REJ = null;

  function loadLLM() {
    if (LLM) return Promise.resolve(LLM);
    return fetch('llm.json', { cache: 'default' })
      .then(function (r) {
        if (!r.ok) throw new Error('llm.json HTTP ' + r.status);
        return r.json();
      })
      .then(function (d) { LLM = d; return LLM; });
  }

  function loadREJ() {
    if (REJ !== null) return Promise.resolve(REJ);
    return fetch('llm-rejects.json', { cache: 'default' })
      .then(function (r) {
        if (!r.ok) throw new Error('llm-rejects.json HTTP ' + r.status);
        return r.json();
      })
      .then(function (d) { REJ = d || {}; return REJ; })
      .catch(function () { REJ = {}; return REJ; }); // optional data — never block the replay
  }

  var REJ_REASONS = ['not a valid word', 'wrong length', 'unparseable'];

  // Per-language board dimensions, matching the game board: wordle_jam is
  // 4 MORA tiles wide (a tile may hold 2 kana: って / きょ) and gets 8
  // rows; every other language is the classic 5x6.
  function boardDims(lang) {
    if (lang === 'wordle_jam') return { cols: 4, rows: 8 };
    return { cols: 5, rows: 6 };
  }

  // Tile a guess string into board tiles. wordle_jam guesses are 4-6 raw
  // kana but exactly 4 MORA tiles (sokuon/yoon glue), so reuse the game
  // page's own tiler; other languages are one tile per character.
  function tileGuess(lang, guess) {
    if (lang === 'wordle_jam' && typeof window.jaToMoraTiles === 'function') {
      return window.jaToMoraTiles(guess);
    }
    return Array.from(guess);
  }

  function resultLabel(play) {
    if (!play) return { text: '—', cls: 'na' };
    var r = play[1];
    if (r === 'win') return { text: 'Won in ' + play[2] + (play[2] === 1 ? ' guess' : ' guesses') + ' 🎉', cls: 'win' };
    if (r === 'aborted') return { text: 'Aborted after ' + play[2] + ' guesses (no final answer)', cls: 'aborted' };
    return { text: 'Lost after ' + play[2] + ' guesses', cls: 'loss' };
  }

  // Build the overlay DOM once
  var el = { overlay: null, title: null, boards: null, stats: null, playsByModel: null, lang: null, target: null };

  function buildDom() {
    var ov = document.createElement('div');
    ov.id = 'replay-overlay';
    ov.innerHTML =
      '<div id="replay-head">' +
      '  <h2 id="replay-title"></h2>' +
      '  <button id="replay-close">✕ Close</button>' +
      '</div>' +
      '<div id="replay-controls">' +
      '  <button id="replay-play">▶ Play</button>' +
      '  <button id="replay-speed" data-speed="0.5">0.5×</button>' +
      '  <span id="replay-count" style="font-size:.75rem;opacity:.7"></span>' +
      '</div>' +
      '<div id="replay-body">' +
      '  <div id="replay-boards"></div>' +
      '  <div id="replay-stats"><h3>LLM averages — this language</h3><div id="replay-stats-rows"></div>' +
      '    <div id="replay-human" style="margin-top:10px;font-size:.75rem"></div></div>' +
      '</div>' +
      '<div id="replay-note">Replays are reconstructed from recorded LLM benchmark games on the same word. ' +
      'Colors are the exact feedback each model received during the benchmark. ' +
      'Shaking tiles with a red toast are rejected attempts (wrong length / not a valid word / unparseable) — ' +
      'the model had to start that guess over. Aborted runs ended without a final guess.</div>';
    document.body.appendChild(ov);
    el.overlay = ov;
    el.title = ov.querySelector('#replay-title');
    el.boards = ov.querySelector('#replay-boards');
    el.stats = ov.querySelector('#replay-stats-rows');
    ov.querySelector('#replay-close').onclick = close;
    ov.querySelector('#replay-play').onclick = play;
    var speedBtn = ov.querySelector('#replay-speed');
    speedBtn.onclick = function () {
      var s = parseFloat(speedBtn.dataset.speed || '0.5');
      s = s >= 4 ? 0.25 : s * 2;
      speedBtn.dataset.speed = s;
      speedBtn.textContent = s + '×';
      // Apply immediately: restart playback from the first not-yet-revealed
      // row of each board (tiles mid-flip finish at the old pace).
      if (ov.classList.contains('show') && el.playing) play();
    };
  }

  var timers = [];
  function clearTimers() { timers.forEach(clearTimeout); timers = []; }

  function makeBoard(turns, lang) {
    var dims = boardDims(lang);
    var board = document.createElement('div');
    board.className = 'mboard';
    var rows = [];
    for (var r = 0; r < dims.rows; r++) {
      var row = document.createElement('div');
      row.className = 'mrow';
      row.style.gridTemplateColumns = 'repeat(' + dims.cols + ', 1fr)';
      var tiles = [];
      for (var c = 0; c < dims.cols; c++) {
        var t = document.createElement('div');
        t.className = 'mtile';
        row.appendChild(t);
        tiles.push(t);
      }
      board.appendChild(row);
      rows.push(tiles);
    }
    for (var g = 0; g < Math.min(turns.length, dims.rows); g++) {
      var gl = tileGuess(lang, turns[g][0]);
      for (var c2 = 0; c2 < dims.cols; c2++) {
        var t2 = rows[g][c2];
        t2.textContent = c2 < gl.length ? gl[c2] : '';
        if (t2.textContent.length > 1) t2.setAttribute('data-tile-len', '2');
        t2.classList.add('filled');
      }
    }
    return { el: board, rows: rows, turns: turns, cols: dims.cols };
  }

  // Reveal row `rowIndex` using the stored colors for that turn.
  function reveal(b, rowIndex, delay, speed, cb) {
    var turn = b.turns[rowIndex];
    if (!turn) return;
    var colors = turn[1];
    var gl = tileGuess(el.lang, turn[0]);
    var cols = b.cols;
    b.revealed = Math.max(b.revealed || 0, rowIndex + 1); // progress marker for speed changes
    for (var c = 0; c < cols; c++) {
      (function (col) {
        timers.push(setTimeout(function () {
          var tile = b.rows[rowIndex][col];
          tile.classList.add('flip');
          timers.push(setTimeout(function () {
            tile.classList.remove('flip');
            if (col < gl.length && colors[col]) tile.classList.add(colors[col]);
            if (col === cols - 1) {
              var isWin = turn[0].toLowerCase() === (el.target || '').toLowerCase();
              if (isWin) {
                for (var d = 0; d < cols; d++) {
                  (function (idx) {
                    timers.push(setTimeout(function () { b.rows[rowIndex][idx].classList.add('dance'); }, idx * 90));
                  })(d);
                }
              }
              if (cb) cb();
            }
          }, 140));
        }, col * 190 * speed));
      })(c);
    }
  }

  /* Wave size = number of board columns currently visible, so each wave
     matches one grid row: 3 columns on desktop, 2 on a phone. */
  function currentGroupSize() {
    try {
      var tracks = (window.getComputedStyle(el.boards).gridTemplateColumns || '').split(' ').filter(Boolean);
      if (tracks.length) return tracks.length;
    } catch (e) {}
    return 3;
  }

  // Show a rejected attempt on a board: fill the row the model was aiming at
  // with the (invalid) guess, shake it, show a toast with the reason, then
  // clear it. rowIdx < 0 => toast only (nothing recoverable to display).
  var REJ_CAP = 6; // max toasts animated per board (badge shows the real total)
  function showReject(s, rowIdx, rej, speed) {
    var guess = rej[0], code = rej[1];
    var board = s.board;
    var toast = document.createElement('div');
    toast.className = 'rej-toast';
    toast.innerHTML = '<span class="rej-word">\u2717 ' + (guess ? '\u201c' + guess + '\u201d' : '\u2026') + '</span>' +
      '<span class="rej-why">' + REJ_REASONS[code] + '</span>';
    board.el.appendChild(toast);
    var tiles = (rowIdx >= 0 && board.rows[rowIdx]) ? board.rows[rowIdx] : null;
    timers.push(setTimeout(function () {
      toast.classList.add('show');
      if (tiles && guess) {
        // Rejected guesses can be malformed (wrong length), so the tiler may
        // return more tiles than the row has — clip to the row's width.
        var gl = tileGuess(el.lang, guess);
        for (var i = 0; i < tiles.length; i++) {
          tiles[i].textContent = i < gl.length ? gl[i] : '';
          if (tiles[i].textContent.length > 1) tiles[i].setAttribute('data-tile-len', '2');
        }
      }
      if (tiles) {
        for (var j = 0; j < tiles.length; j++) tiles[j].classList.add('shake');
      }
      timers.push(setTimeout(function () {
        if (tiles) {
          for (var k = 0; k < tiles.length; k++) {
            tiles[k].classList.remove('shake');
            tiles[k].textContent = '';
          }
        }
        toast.classList.remove('show');
        timers.push(setTimeout(function () { toast.remove(); }, 250));
      }, 950 * speed));
    }, 40));
  }

  // Defensive normalizer for a model's reject list. llm-rejects.json values
  // should be arrays of [guessOrNull, reasonCode, turnIdx]; a manual data
  // merge once produced doubly-nested {model: [...]} dicts. Coerce any bad
  // shape to [] and drop malformed entries so one bad record can never kill
  // the whole replay.
  function normalizeRejs(raw) {
    var v = raw;
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      var first = v[Object.keys(v)[0]];
      v = Array.isArray(first) ? first : [];
    }
    if (!Array.isArray(v)) v = [];
    return v.filter(function (e) {
      return Array.isArray(e) && e.length >= 3 &&
             typeof e[2] === 'number';
    });
  }

  function play() {
    clearTimers();
    var speed = 1 / parseFloat((el.overlay.querySelector('#replay-speed') || {}).dataset.speed || '1');
    el.playing = true;
    var cards = Array.prototype.slice.call(el.boards.querySelectorAll('.llm-card'));
    var seq = [];
    var cols = boardDims(el.lang).cols;
    cards.forEach(function (card) {
      var key = card.dataset.model;
      var playRec = el.playsByModel[key];
      var old = card.querySelector('.mboard');
      // Keep an in-progress board so a speed change can resume from its
      // reveal position instead of rebuilding from scratch.
      var b = old ? old.__board : null;
      if (old) old.remove();
      var turns = (playRec && playRec[0]) ? playRec[0] : [];
      if (!b || b.turns.length !== turns.length) b = makeBoard(turns, el.lang);
      b.el.__board = b;
      card.appendChild(b.el);
      // rejected attempts grouped by the valid-turn count at the moment of rejection
      var rejByTurn = {};
      normalizeRejs(el.rejByModel[key]).forEach(function (r) {
        (rejByTurn[r[2]] = rejByTurn[r[2]] || []).push(r);
      });
      seq.push({ card: card, board: b, rows: b.turns.length, rejByTurn: rejByTurn });
    });
    var rowTime = cols * 190 * speed + 90 * speed; // time to reveal one row + gap
    var rejTime = 1050 * speed; // time per rejected attempt
    var groupGap = 600 * speed; // pause between waves
    var GROUP_SIZE = currentGroupSize(); // 3 on desktop, 2 (or 1) when the grid is narrower
    var base = 150;
    var t = base;
    for (var i = 0; i < seq.length; i += GROUP_SIZE) {
      var group = seq.slice(i, i + GROUP_SIZE);
      var gStart = t;
      group.forEach(function (s) {
        var bt = gStart;
        var startRow = s.board.revealed || 0; // resume point after a speed change
        for (var r = startRow; r < s.rows; r++) {
          var rejs = (s.rejByTurn[r] || []).slice(0, REJ_CAP);
          rejs.forEach(function (rej, j) {
            (function (rej, at) {
              timers.push(setTimeout(function () { showReject(s, r, rej, speed); }, at));
            })(rej, bt + j * rejTime);
          });
          bt += rejs.length * rejTime;
          (function (r, at) {
            timers.push(setTimeout(function () { reveal(s.board, r, 0, speed, null); }, at));
          })(r, bt);
          bt += rowTime;
        }
        // rejections after the last valid turn (common in aborted games)
        var tail = [];
        Object.keys(s.rejByTurn).forEach(function (k) {
          if (parseInt(k, 10) >= s.rows) tail = tail.concat(s.rejByTurn[k]);
        });
        if (startRow === 0) {
          tail.slice(0, REJ_CAP).forEach(function (rej, j) {
            (function (rej, at) {
              timers.push(setTimeout(function () { showReject(s, -1, rej, speed); }, at));
            })(rej, bt + j * rejTime);
          });
          bt += Math.min(tail.length, REJ_CAP) * rejTime;
        }
        s.boardDur = bt - gStart;
      });
      var gMax = Math.max.apply(null, group.map(function (s) { return s.boardDur; }));
      t = gStart + gMax + groupGap;
    }
    var total = t + 900;
    var countEl = el.overlay.querySelector('#replay-count');
    countEl.textContent = 'Playing…';
    timers.push(setTimeout(function () { countEl.textContent = ''; el.playing = false; }, total));
  }

  function render(lang, target) {
    clearTimers();
    var games = (LLM.games || {})[lang] || {};
    var g = games[target.toLowerCase()];
    var gameName = null;
    try { gameName = (typeof GAME_DATA !== 'undefined' && GAME_DATA[lang] && GAME_DATA[lang].name) || null; } catch (e) {}
    if (!gameName) gameName = lang;
    el.title.textContent = 'How the LLMs played ' + target;
    var statsH3 = el.overlay.querySelector('#replay-stats h3');
    if (statsH3) statsH3.textContent = 'LLM averages — ' + gameName;

    el.boards.innerHTML = '';
    el.playsByModel = {};
    el.rejByModel = ((REJ || {})[lang] || {})[target.toLowerCase()] || {};
    // Board order = this language's win rate (overall as fallback), so the
    // first wave of the replay is the top 3 for this language.
    var statsLangOrder = ((LLM.stats || {}).by_lang || {})[lang] || {};
    var overallOrder = (LLM.stats || {}).overall || {};
    var sortedModels = (LLM.models || []).slice().sort(function (a, b) {
      function wr(m) {
        var s = statsLangOrder[m.key] || overallOrder[m.key];
        return s ? s.win_rate : -1;
      }
      return wr(b) - wr(a);
    });
    if (g) {
      sortedModels.forEach(function (m) {
        var p = g.p[m.key];
        el.playsByModel[m.key] = p || null;
        var card = document.createElement('div');
        card.className = 'llm-card';
        card.dataset.model = m.key;
        var lab = resultLabel(p);
        var params = m.params ? ' <span class="params">' + m.params + '</span>' : '';
        var rejs = normalizeRejs(el.rejByModel[m.key]);
        var badge = rejs.length ? ' <span class="rej-badge" title="Rejected attempts — wrong length / not a valid word / unparseable. Watch them shake out during playback.">\u26a0 ' + rejs.length + ' rejected</span>' : '';
        card.innerHTML = '<div class="llm-card-name"><span>' + m.name + params + '</span></div>' +
          '<div class="llm-card-result ' + lab.cls + '">' + lab.text + badge + '</div>';
        el.boards.appendChild(card);
      });
    } else {
      el.boards.innerHTML = '<p style="font-size:.85rem;opacity:.7">No recorded LLM games for this word in this language.</p>';
    }

    // side stats: per-model win rate + avg guesses for this language
    var stats = statsLangOrder;
    var rowsHtml = '';
    sortedModels.forEach(function (m) {
      var s = stats[m.key];
      if (!s) return;
      var wr = Math.round(s.win_rate * 100);
      rowsHtml += '<div class="llm-stat-row"><span class="nm" title="' + m.key + '">' + m.name + '</span>' +
        '<span class="ag" title="avg guesses">~' + s.avg_guesses.toFixed(1) + '</span>' +
        '<span class="wr">' + wr + '%</span></div>';
    });
    el.stats.innerHTML = rowsHtml;

    var humanHtml = '';
    try {
      var res = JSON.parse(localStorage.getItem('human-wordle-results') || '[]');
      var mine = res.filter(function (r) { return r.lang === lang && r.target_word && r.target_word.toLowerCase() === target.toLowerCase(); });
      if (mine.length) {
        var last = mine[mine.length - 1];
        humanHtml = 'You played this word ' + mine.length + ' time(s) in this browser — last: ' +
          (last.won ? 'won in ' + last.guess_count + ' guesses 🎉' : 'lost after ' + last.guess_count + ' guesses');
      }
    } catch (e) {}
    var he = el.overlay.querySelector('#replay-human');
    if (he) he.innerHTML = humanHtml;

    el.overlay.classList.add('show');
    timers.push(setTimeout(play, 300));
  }

  function show(lang, target) {
    if (!el.overlay) buildDom();
    el.lang = lang;
    el.target = target;
    Promise.all([loadLLM(), loadREJ()]).then(function () { render(lang, target); })
      .catch(function (err) { alert('Could not load LLM data (llm.json): ' + err.message); });
  }

  function close() {
    clearTimers();
    el.playing = false;
    if (el.overlay) el.overlay.classList.remove('show');
  }

  global.LLMReplay = { show: show, close: close };
})(window);
