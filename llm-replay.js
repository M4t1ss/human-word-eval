/* LLMReplay — animated replay of how each LLM played the word the human just played.
 * Loads llm.json (served statically) and renders one mini-board per model.
 *
 * llm.json shape (relevant parts):
 *   models: [{key,name,params,...}]
 *   games:  { [lang]: { [wordLower]: { t: tier, p: { [modelKey]: [turns, result, guessCount] } } } }
 *     where turns = [[guessStr, [c0,c1,c2,c3,c4]], ...]  (colors: green|yellow|grey)
 *   stats:  { overall:{...}, by_lang:{...}, by_tier:{...} }
 */
(function (global) {
  'use strict';

  var LLM = null;

  function loadLLM() {
    if (LLM) return Promise.resolve(LLM);
    return fetch('llm.json', { cache: 'force-cache' })
      .then(function (r) {
        if (!r.ok) throw new Error('llm.json HTTP ' + r.status);
        return r.json();
      })
      .then(function (d) { LLM = d; return LLM; });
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
      '  <button id="replay-speed" data-speed="1">1×</button>' +
      '  <span id="replay-count" style="font-size:.75rem;opacity:.7"></span>' +
      '</div>' +
      '<div id="replay-body">' +
      '  <div id="replay-boards"></div>' +
      '  <div id="replay-stats"><h3>LLM averages — this language</h3><div id="replay-stats-rows"></div>' +
      '    <div id="replay-human" style="margin-top:10px;font-size:.75rem"></div></div>' +
      '</div>' +
      '<div id="replay-note">Replays are reconstructed from recorded LLM benchmark games on the same word. ' +
      'Colors are the exact feedback each model received during the benchmark. ' +
      'Aborted runs ended without a final guess (format failures / repeated invalid guesses).</div>';
    document.body.appendChild(ov);
    el.overlay = ov;
    el.title = ov.querySelector('#replay-title');
    el.boards = ov.querySelector('#replay-boards');
    el.stats = ov.querySelector('#replay-stats-rows');
    ov.querySelector('#replay-close').onclick = close;
    ov.querySelector('#replay-play').onclick = play;
    var speedBtn = ov.querySelector('#replay-speed');
    speedBtn.onclick = function () {
      var s = parseFloat(speedBtn.dataset.speed || '1');
      s = s >= 4 ? 0.5 : s * 2;
      speedBtn.dataset.speed = s;
      speedBtn.textContent = s + '×';
    };
  }

  var timers = [];
  function clearTimers() { timers.forEach(clearTimeout); timers = []; }

  function makeBoard(turns) {
    var board = document.createElement('div');
    board.className = 'mboard';
    var rows = [];
    for (var r = 0; r < 6; r++) {
      var row = document.createElement('div');
      row.className = 'mrow';
      var tiles = [];
      for (var c = 0; c < 5; c++) {
        var t = document.createElement('div');
        t.className = 'mtile';
        row.appendChild(t);
        tiles.push(t);
      }
      board.appendChild(row);
      rows.push(tiles);
    }
    for (var g = 0; g < turns.length; g++) {
      var gl = Array.from(turns[g][0]);
      for (var c2 = 0; c2 < 5; c2++) {
        var t2 = rows[g][c2];
        t2.textContent = c2 < gl.length ? gl[c2] : '';
        t2.classList.add('filled');
      }
    }
    return { el: board, rows: rows, turns: turns };
  }

  // Reveal row `rowIndex` using the stored colors for that turn.
  function reveal(b, rowIndex, delay, speed, cb) {
    var turn = b.turns[rowIndex];
    if (!turn) return;
    var colors = turn[1];
    var gl = Array.from(turn[0]);
    for (var c = 0; c < 5; c++) {
      (function (col) {
        timers.push(setTimeout(function () {
          var tile = b.rows[rowIndex][col];
          tile.classList.add('flip');
          timers.push(setTimeout(function () {
            tile.classList.remove('flip');
            if (col < gl.length && colors[col]) tile.classList.add(colors[col]);
            if (col === 4) {
              var isWin = turn[0].toLowerCase() === (el.target || '').toLowerCase();
              if (isWin) {
                for (var d = 0; d < 5; d++) {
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

  // Rows of the board grid (at the usual width) hold 3 cards — play the LLMs
  // in waves of 3, in board order (top performers first), so the viewer can
  // actually follow who is doing what.
  var GROUP_SIZE = 3;

  function play() {
    clearTimers();
    var speed = 1 / parseFloat((el.overlay.querySelector('#replay-speed') || {}).dataset.speed || '1');
    var cards = Array.prototype.slice.call(el.boards.querySelectorAll('.llm-card'));
    var seq = [];
    cards.forEach(function (card) {
      var key = card.dataset.model;
      var playRec = el.playsByModel[key];
      var old = card.querySelector('.mboard');
      if (old) old.remove();
      var turns = (playRec && playRec[0]) ? playRec[0] : [];
      var b = makeBoard(turns);
      card.appendChild(b.el);
      seq.push({ card: card, board: b, rows: b.turns.length });
    });
    var rowTime = 5 * 190 * speed + 90 * speed; // time to reveal one row + gap
    var groupGap = 600 * speed; // pause between waves
    var base = 150;
    var t = base;
    for (var i = 0; i < seq.length; i += GROUP_SIZE) {
      var group = seq.slice(i, i + GROUP_SIZE);
      var gStart = t;
      group.forEach(function (s) {
        for (var r = 0; r < s.rows; r++) {
          (function (r) {
            var tt = gStart + r * rowTime;
            timers.push(setTimeout(function () { reveal(s.board, r, 0, speed, null); }, tt));
          })(r);
        }
      });
      var gMax = Math.max.apply(null, group.map(function (s) { return s.rows; }));
      t = gStart + gMax * rowTime + groupGap;
    }
    var total = t + 900;
    var countEl = el.overlay.querySelector('#replay-count');
    countEl.textContent = 'Playing…';
    timers.push(setTimeout(function () { countEl.textContent = ''; }, total));
  }

  function render(lang, target) {
    clearTimers();
    var games = (LLM.games || {})[lang] || {};
    var g = games[target.toLowerCase()];
    el.title.textContent = 'How the LLMs played ' + target;

    el.boards.innerHTML = '';
    el.playsByModel = {};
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
        card.innerHTML = '<div class="llm-card-name"><span>' + m.name + params + '</span></div>' +
          '<div class="llm-card-result ' + lab.cls + '">' + lab.text + '</div>';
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
    loadLLM().then(function () { render(lang, target); })
      .catch(function (err) { alert('Could not load LLM data (llm.json): ' + err.message); });
  }

  function close() {
    clearTimers();
    if (el.overlay) el.overlay.classList.remove('show');
  }

  global.LLMReplay = { show: show, close: close };
})(window);
