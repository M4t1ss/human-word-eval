#!/usr/bin/env python3
import json

with open('embedded_data.json', 'r') as f:
    data = json.load(f)

GAME_DATA_JSON = json.dumps(data, ensure_ascii=False)

html = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Word Game Experiment</title>
<style>
:root {
  --green: #6aaa64;
  --yellow: #c9b458;
  --grey: #787c7e;
  --bg: #ffffff;
  --text: #1a1a1b;
  --border: #d3d6da;
  --tile-empty: #ffffff;
  --tile-border: #d3d6da;
  --tile-active: #878a8c;
  --key-bg: #d3d6da;
  --key-text: #1a1a1b;
  --modal-bg: rgba(0,0,0,0.5);
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #121213;
    --text: #ffffff;
    --border: #3a3a3c;
    --tile-empty: #121213;
    --tile-border: #3a3a3c;
    --tile-active: #5a5a5c;
    --key-bg: #818384;
    --key-text: #ffffff;
  }
}
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: 'Helvetica Neue', Arial, sans-serif;
  background: var(--bg);
  color: var(--text);
  display: flex;
  flex-direction: column;
  align-items: center;
  min-height: 100vh;
  padding: 10px;
  user-select: none;
}
h1 {
  font-size: clamp(1.2rem, 4vw, 2rem);
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  border-bottom: 2px solid var(--text);
  padding-bottom: 8px;
  margin-bottom: 12px;
  text-align: center;
}
#selectors {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  width: 100%;
  max-width: 540px;
}
#lang-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
  width: 100%;
}
.lang-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 8px 4px;
  border: 2px solid var(--border);
  border-radius: 8px;
  background: var(--tile-empty);
  color: var(--text);
  cursor: pointer;
  font-size: 0.72rem;
  font-weight: 600;
  transition: all .15s;
}
.lang-btn .flag { font-size: 1.5rem; }
.lang-btn:hover { border-color: var(--tile-active); }
.lang-btn.active { border-color: var(--green); background: rgba(106,170,100,.12); }
#diff-row { display: flex; gap: 6px; width: 100%; }
.diff-btn {
  flex: 1;
  padding: 8px 4px;
  border: 2px solid var(--border);
  border-radius: 8px;
  background: var(--tile-empty);
  color: var(--text);
  cursor: pointer;
  font-size: 0.78rem;
  font-weight: 600;
  transition: all .15s;
  text-align: center;
}
.diff-btn:hover { border-color: var(--tile-active); }
.diff-btn.active { border-color: var(--yellow); background: rgba(201,180,88,.12); }
#action-row { display: flex; gap: 6px; width: 100%; }
#action-row button {
  flex: 1;
  padding: 7px 4px;
  border: 2px solid var(--border);
  border-radius: 8px;
  background: var(--tile-empty);
  color: var(--text);
  cursor: pointer;
  font-size: 0.75rem;
  font-weight: 600;
  transition: all .15s;
  text-align: center;
}
#action-row button:hover { border-color: var(--tile-active); }
#board-container { display: flex; justify-content: center; margin: 14px 0; }
#board { display: grid; grid-template-rows: repeat(6, 1fr); gap: 5px; }
.row { display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px; }
.tile {
  width: clamp(52px, 18vw, 62px);
  height: clamp(52px, 18vw, 62px);
  border: 2px solid var(--tile-border);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: clamp(1.5rem, 5vw, 2rem);
  font-weight: 700;
  text-transform: uppercase;
  background: var(--tile-empty);
  color: var(--text);
}
.tile.filled { border-color: var(--tile-active); }
.tile.active { animation: pop .1s ease; }
@keyframes pop { 50% { transform: scale(1.12); } }
.tile.flip { animation: flip .3s ease-in forwards; }
@keyframes flip {
  0%   { transform: rotateX(0); }
  50%  { transform: rotateX(90deg); }
  100% { transform: rotateX(0); }
}
.tile.green  { background: var(--green); border-color: var(--green); color: #fff; }
.tile.yellow { background: var(--yellow); border-color: var(--yellow); color: #fff; }
.tile.grey   { background: var(--grey);   border-color: var(--grey);   color: #fff; }
.tile.dance  { animation: dance .5s ease-in-out; }
@keyframes dance {
  0%,100% { transform: translateY(0); }
  25% { transform: translateY(-10px); }
  75% { transform: translateY(-5px); }
}
#ja-input-wrap { display: none; justify-content: center; margin: 4px 0 8px; }
#ja-input-wrap.show { display: flex; }
#ja-input {
  width: clamp(180px, 50vw, 280px);
  padding: 10px 14px;
  font-size: 1.4rem;
  text-align: center;
  border: 2px solid var(--tile-active);
  border-radius: 8px;
  background: var(--tile-empty);
  color: var(--text);
  outline: none;
  font-weight: 600;
}
#keyboard { margin: 0 auto; max-width: 540px; width: 100%; }
.kb-row { display: flex; justify-content: center; gap: 4px; margin-bottom: 5px; }
.key {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: clamp(24px, 6.5vw, 36px);
  height: clamp(44px, 11vw, 54px);
  border: none;
  border-radius: 6px;
  background: var(--key-bg);
  color: var(--key-text);
  font-size: clamp(0.72rem, 2.2vw, 0.9rem);
  font-weight: 700;
  cursor: pointer;
  text-transform: uppercase;
  padding: 0 2px;
}
.key:hover { opacity: .85; }
.key.green  { background: var(--green); color: #fff; }
.key.yellow { background: var(--yellow); color: #fff; }
.key.grey   { background: var(--grey);   color: #fff; }
.key.wide { min-width: clamp(44px, 11vw, 60px); font-size: clamp(0.65rem, 1.8vw, 0.75rem); }
#toast {
  position: fixed;
  top: 12%;
  left: 50%;
  transform: translateX(-50%);
  background: var(--text);
  color: var(--bg);
  padding: 12px 24px;
  border-radius: 8px;
  font-weight: 700;
  font-size: 0.95rem;
  z-index: 1000;
  opacity: 0;
  pointer-events: none;
  transition: opacity .2s;
}
#toast.show { opacity: 1; }
#overlay {
  display: none;
  position: fixed;
  inset: 0;
  background: rgba(0,0,0,.55);
  z-index: 900;
  justify-content: center;
  align-items: center;
}
#overlay.show { display: flex; }
#overlay-box {
  background: var(--tile-empty);
  color: var(--text);
  border-radius: 14px;
  padding: 28px 32px;
  max-width: 380px;
  width: 90%;
  text-align: center;
  box-shadow: 0 8px 30px rgba(0,0,0,.35);
}
#overlay-box h2 { margin-bottom: 8px; }
#overlay-box p { margin-bottom: 14px; font-size: 0.95rem; line-height: 1.5; }
#overlay-box button {
  padding: 10px 28px;
  border: none;
  border-radius: 8px;
  background: var(--green);
  color: #fff;
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
}
#overlay-box button:hover { opacity: .88; }
#stats-overlay {
  display: none;
  position: fixed;
  inset: 0;
  background: var(--modal-bg);
  z-index: 950;
  justify-content: center;
  align-items: center;
}
#stats-overlay.show { display: flex; }
#stats-box {
  background: var(--tile-empty);
  color: var(--text);
  border-radius: 14px;
  padding: 24px 28px;
  max-width: 420px;
  width: 92%;
  max-height: 80vh;
  overflow-y: auto;
  box-shadow: 0 8px 30px rgba(0,0,0,.35);
  position: relative;
}
#stats-box h2 { text-align: center; margin-bottom: 14px; }
#stats-close {
  position: absolute;
  top: 10px;
  right: 14px;
  background: none;
  border: none;
  font-size: 1.4rem;
  cursor: pointer;
  color: var(--text);
}
.stat-table { width: 100%; border-collapse: collapse; margin-bottom: 14px; }
.stat-table th, .stat-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--border);
  font-size: 0.85rem;
  text-align: center;
}
.stat-table th:first-child, .stat-table td:first-child { text-align: left; }
.stat-total { font-weight: 700; font-size: 1.05rem; margin-bottom: 10px; text-align: center; }
.hidden { display: none !important; }
@keyframes shake {
  0%,100% { transform: translateX(0); }
  20% { transform: translateX(-6px); }
  40% { transform: translateX(6px); }
  60% { transform: translateX(-4px); }
  80% { transform: translateX(4px); }
}
#nav-row { margin: 6px 0 2px; }
#btn-leaderboard {
  color: var(--text);
  text-decoration: none;
  font-size: 0.85rem;
  font-weight: 600;
  border-bottom: 1px dashed var(--border);
}
#btn-leaderboard:hover { border-bottom-color: var(--text); }
#ol-btns { display: flex; gap: 10px; justify-content: center; }
#ol-btns .llm-btn {
  background: var(--key-bg);
  color: var(--key-text);
  padding: 10px 18px;
  border: none;
  border-radius: 8px;
  font-size: 0.9rem;
  font-weight: 700;
  cursor: pointer;
}
#ol-btns .llm-btn:hover { opacity: .88; }
#replay-overlay {
  display: none;
  position: fixed;
  inset: 0;
  background: var(--bg);
  z-index: 1000;
  flex-direction: column;
  overflow-y: auto;
  padding: 16px;
}
#replay-overlay.show { display: flex; }
#replay-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  max-width: 1200px;
  width: 100%;
  margin: 0 auto 10px;
}
#replay-head h2 { font-size: 1.15rem; font-weight: 700; }
#replay-close {
  background: none;
  border: 2px solid var(--border);
  border-radius: 8px;
  padding: 6px 14px;
  font-size: 0.9rem;
  font-weight: 700;
  cursor: pointer;
  color: var(--text);
}
#replay-close:hover { border-color: var(--text); }
#replay-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  max-width: 1200px;
  width: 100%;
  margin: 0 auto 14px;
}
#replay-controls button, #replay-controls select {
  padding: 6px 12px;
  border: 2px solid var(--border);
  border-radius: 8px;
  background: var(--tile-empty);
  color: var(--text);
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
}
#replay-controls button.active { border-color: var(--green); }
#replay-body {
  display: flex;
  gap: 18px;
  max-width: 1200px;
  width: 100%;
  margin: 0 auto;
  align-items: flex-start;
}
#replay-boards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px;
  flex: 1;
}
.llm-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px;
  background: var(--tile-empty);
}
.llm-card-name {
  font-size: 0.8rem;
  font-weight: 700;
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 6px;
}
.llm-card-name .params { font-weight: 400; font-size: 0.7rem; color: var(--text); opacity: .6; }
.llm-card-result {
  font-size: 0.72rem;
  font-weight: 700;
  margin: 2px 0 6px;
}
.llm-card-result.win { color: var(--green); }
.llm-card-result.loss { color: var(--grey); }
.llm-card-result.aborted { color: var(--yellow); }
.llm-card-result.na { opacity: .5; }
.mboard { display: grid; gap: 3px; }
.mrow { display: grid; grid-template-columns: repeat(5, 1fr); gap: 3px; }
.mtile {
  aspect-ratio: 1;
  border: 1.5px solid var(--tile-border);
  border-radius: 3px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: clamp(0.7rem, 2.2vw, 1rem);
  font-weight: 700;
  background: var(--tile-empty);
  color: var(--text);
  overflow: hidden;
}
.mtile.filled { border-color: var(--tile-active); }
.mtile.flip { animation: flip .25s ease-in forwards; }
.mtile.green  { background: var(--green); border-color: var(--green); color: #fff; }
.mtile.yellow { background: var(--yellow); border-color: var(--yellow); color: #fff; }
.mtile.grey   { background: var(--grey); border-color: var(--grey); color: #fff; }
.mtile.dance  { animation: dance .5s ease-in-out; }
#replay-stats {
  width: 280px;
  flex-shrink: 0;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  background: var(--tile-empty);
  max-height: 75vh;
  overflow-y: auto;
}
#replay-stats h3 { font-size: 0.85rem; margin-bottom: 8px; text-transform: uppercase; letter-spacing: .04em; }
.llm-stat-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 0;
  font-size: 0.75rem;
  border-bottom: 1px solid var(--border);
}
.llm-stat-row .nm { flex: 1; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.llm-stat-row .wr { font-weight: 700; width: 42px; text-align: right; }
.llm-stat-row .ag { width: 34px; text-align: right; opacity: .7; }
#replay-note {
  max-width: 1200px;
  width: 100%;
  margin: 12px auto 0;
  font-size: 0.75rem;
  opacity: .65;
}
@media (max-width: 900px) {
  #replay-body { flex-direction: column; }
  #replay-stats { width: 100%; max-height: none; }
}
</style>
</head>
<body>

<h1>Word Game Experiment</h1>

<div id="nav-row">
  <a id="btn-leaderboard" href="leaderboard.html">&#127942; LLM Leaderboard</a>
</div>

<div id="selectors">
  <div id="lang-grid"></div>
  <div id="diff-row">
    <button class="diff-btn" data-diff="high">High</button>
    <button class="diff-btn" data-diff="medium">Medium</button>
    <button class="diff-btn" data-diff="low">Low</button>
  </div>
  <div id="action-row">
    <button id="btn-stats">&#128202; Stats</button>
    <button id="btn-export">&#128190; Export</button>
  </div>
</div>

<div id="board-container">
  <div id="board"></div>
</div>

<div id="ja-input-wrap">
  <input id="ja-input" type="text" maxlength="5" placeholder="&#20837;&#25163;&#12375;&#12390;&#12384;&#12367;&#12385;(5&#23383;)">
</div>

<div id="keyboard"></div>
<div id="toast"></div>

<div id="overlay">
  <div id="overlay-box">
    <h2 id="ol-title"></h2>
    <p id="ol-msg"></p>
    <div id="ol-btns">
      <button id="ol-btn">Play Again</button>
      <button id="ol-llm-btn" class="llm-btn">&#129302; See how LLMs played</button>
    </div>
  </div>
</div>

<div id="stats-overlay">
  <div id="stats-box">
    <button id="stats-close">&#10005;</button>
    <h2>Stats</h2>
    <div id="stats-content"></div>
  </div>
</div>

<script>
const GAME_DATA = GAME_DATA_PLACEHOLDER;

const KB_QWERTY = [
  ['q','w','e','r','t','y','u','i','o','p'],
  ['a','s','d','f','g','h','j','k','l'],
  ['z','x','c','v','b','n','m']
];

const LANG_EXTRA = {
  wordle_de: ['ä','ö','ü','ß'],
  wordle_es: ['ñ'],
  wordle_et: ['ä','ö','ü'],
  wordle_fr: ['à','â','æ','ç','é','è','ê','ë','î','ï','ô','œ','ù','û','ü'],
  wordle_lt: ['ą','č','ę','ė','į','š','ū','ų','ž'],
  wordle_lv: ['ā','č','ē','ģ','ī','ķ','ļ','ņ','š','ū','ž'],
  wordle_pt: ['ã','â','ç','é','ê','í','ó','ô','õ']
};

let state = {
  lang: null,
  difficulty: null,
  target: null,
  row: 0,
  col: 0,
  guesses: [],
  won: false,
  gameOver: true,
  validSet: null
};

const boardEl = document.getElementById('board');
const keyboardEl = document.getElementById('keyboard');
const toastEl = document.getElementById('toast');
const overlayEl = document.getElementById('overlay');
const olTitle = document.getElementById('ol-title');
const olMsg = document.getElementById('ol-msg');
const olBtn = document.getElementById('ol-btn');
const langGrid = document.getElementById('lang-grid');
const jaWrap = document.getElementById('ja-input-wrap');
const jaInput = document.getElementById('ja-input');
const statsOv = document.getElementById('stats-overlay');
const statsCont = document.getElementById('stats-content');

function init() {
  buildLangGrid();
  buildBoard();
  selectLang('wordle');
  selectDiff('medium');
}

function buildLangGrid() {
  langGrid.innerHTML = '';
  for (const [key, v] of Object.entries(GAME_DATA)) {
    const btn = document.createElement('button');
    btn.className = 'lang-btn';
    btn.dataset.lang = key;
    btn.innerHTML = '<span class="flag">' + v.flag + '</span>' + v.name;
    btn.onclick = (function(k) { return function() { selectLang(k); }; })(key);
    langGrid.appendChild(btn);
  }
}

function selectLang(lang) {
  state.lang = lang;
  state.difficulty = null;
  state.target = null;
  state.row = 0;
  state.col = 0;
  state.guesses = [];
  state.won = false;
  state.gameOver = true;
  document.querySelectorAll('.lang-btn').forEach(function(b) {
    b.classList.toggle('active', b.dataset.lang === lang);
  });
  document.querySelectorAll('.diff-btn').forEach(function(b) { b.classList.remove('active'); });
  buildBoard();
  buildKeyboard();
  jaWrap.classList.toggle('show', GAME_DATA[lang].input_type === 'text');
}

function selectDiff(diff) {
  if (!state.lang) return;
  var words = GAME_DATA[state.lang].target_words[diff];
  if (!words || words.length === 0) { showToast('No words for this difficulty'); return; }
  state.difficulty = diff;
  state.target = words[Math.floor(Math.random() * words.length)];
  var vw = GAME_DATA[state.lang].valid_words || [];
  state.validSet = new Set(vw);
  state.row = 0;
  state.col = 0;
  state.guesses = [];
  state.won = false;
  state.gameOver = false;
  document.querySelectorAll('.diff-btn').forEach(function(b) {
    b.classList.toggle('active', b.dataset.diff === diff);
    var cnt = GAME_DATA[state.lang].target_words[b.dataset.diff].length;
    b.textContent = b.dataset.diff.charAt(0).toUpperCase() + b.dataset.diff.slice(1) + ' (' + cnt + ')';
  });
  buildBoard();
}

function buildBoard() {
  boardEl.innerHTML = '';
  for (var r = 0; r < 6; r++) {
    var row = document.createElement('div');
    row.className = 'row';
    for (var c = 0; c < 5; c++) {
      var tile = document.createElement('div');
      tile.className = 'tile';
      tile.id = 'tile-' + r + '-' + c;
      row.appendChild(tile);
    }
    boardEl.appendChild(row);
  }
}

function buildKeyboard() {
  keyboardEl.innerHTML = '';
  var lang = state.lang;
  var info = GAME_DATA[lang];
  if (info.input_type === 'text') {
    if (lang === 'wordle_ja') {
      keyboardEl.classList.remove('hidden');
      var rows = [
        ['あ','い','う','え','お','か','き','く','け','こ'],
        ['さ','し','す','せ','そ','た','ち','つ','て','と'],
        ['な','に','ぬ','ね','の','は','ひ','ふ','へ','ほ'],
        ['ま','み','む','め','も','や','ゆ','よ','ら','り'],
        ['Enter','る','れ','ろ','わ','ん','が','ぎ','ぐ','げ','ご','⌫']
      ];
      for (var rr = 0; rr < rows.length; rr++) {
        keyboardEl.appendChild(makeRow(rows[rr]));
      }
      return;
    }
    keyboardEl.classList.add('hidden');
    return;
  }
  keyboardEl.classList.remove('hidden');
  var extras = LANG_EXTRA[lang] || [];
  keyboardEl.appendChild(makeRow(KB_QWERTY[0].concat(extras.slice(0, 5))));
  keyboardEl.appendChild(makeRow(KB_QWERTY[1]));
  keyboardEl.appendChild(makeRow(['Enter'].concat(KB_QWERTY[2]).concat(extras.slice(5)).concat(['⌫'])));
}

function makeRow(keys) {
  var div = document.createElement('div');
  div.className = 'kb-row';
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    var btn = document.createElement('button');
    var isWide = (k === 'Enter' || k === '⌫');
    btn.className = 'key' + (isWide ? ' wide' : '');
    btn.textContent = k;
    btn.dataset.key = k;
    btn.onclick = (function(key) { return function() { handleKey(key); }; })(k);
    div.appendChild(btn);
  }
  return div;
}

function handleKey(key) {
  if (state.gameOver) return;
  if (key === 'Enter') { submitGuess(); }
  else if (key === '⌫' || key === 'Backspace') { deleteLetter(); }
  else if (key.length === 1) { addLetter(key); }
}

function addLetter(ch) {
  if (state.col >= 5) return;
  var tile = document.getElementById('tile-' + state.row + '-' + state.col);
  tile.textContent = ch;
  tile.classList.add('filled', 'active');
  setTimeout(function() { tile.classList.remove('active'); }, 100);
  state.col++;
}

function deleteLetter() {
  if (state.col <= 0) return;
  state.col--;
  var tile = document.getElementById('tile-' + state.row + '-' + state.col);
  tile.textContent = '';
  tile.classList.remove('filled');
}

function submitGuess() {
  if (state.col < 5) { showToast('Not enough letters'); shakeRow(); return; }
  var guess = '';
  for (var c = 0; c < 5; c++) {
    guess += document.getElementById('tile-' + state.row + '-' + c).textContent;
  }
  // Validate
  var lang = state.lang;
  if (!state.validSet.has(guess.toLowerCase())) {
    showToast('Not in word list');
    shakeRow();
    return;
  }
  var colors = evaluate(guess, state.target);
  state.guesses.push(guess);
  var row = state.row;
  animateTiles(row, colors, function() {
    updateKeyboard(guess, colors);
    if (guess.toLowerCase() === state.target.toLowerCase()) {
      state.won = true;
      state.gameOver = true;
      for (var c2 = 0; c2 < 5; c2++) {
        (function(idx) {
          setTimeout(function() {
            document.getElementById('tile-' + row + '-' + idx).classList.add('dance');
          }, idx * 100);
        })(c2);
      }
      saveResult();
      setTimeout(function() { showOverlay(true); }, 900);
    } else if (state.row >= 5) {
      state.gameOver = true;
      saveResult();
      setTimeout(function() { showOverlay(false); }, 500);
    } else {
      state.row++;
      state.col = 0;
    }
  });
  // Clear Japanese input
  if (jaWrap.classList.contains('show')) jaInput.value = '';
}

function evaluate(guess, target) {
  var g = guess.toLowerCase();
  var t = target.toLowerCase();
  var colors = ['grey','grey','grey','grey','grey'];
  var tChars = t.split('');
  var used = [false,false,false,false,false];
  for (var i = 0; i < 5; i++) {
    if (g[i] === tChars[i]) { colors[i] = 'green'; used[i] = true; }
  }
  for (var i = 0; i < 5; i++) {
    if (colors[i] === 'green') continue;
    for (var j = 0; j < 5; j++) {
      if (used[j]) continue;
      if (g[i] === tChars[j]) { colors[i] = 'yellow'; used[j] = true; break; }
    }
  }
  return colors;
}

function animateTiles(row, colors, callback) {
  var done = 0;
  for (var c = 0; c < 5; c++) {
    (function(col) {
      setTimeout(function() {
        var tile = document.getElementById('tile-' + row + '-' + col);
        tile.classList.add('flip');
        setTimeout(function() {
          tile.classList.remove('flip');
          tile.classList.add(colors[col]);
          done++;
          if (done === 5) callback();
        }, 150);
      }, col * 300);
    })(c);
  }
}

function shakeRow() {
  var rows = document.querySelectorAll('.row');
  if (rows[state.row]) {
    rows[state.row].style.animation = 'shake .4s';
    setTimeout(function() { rows[state.row].style.animation = ''; }, 400);
  }
}

function updateKeyboard(guess, colors) {
  var keyStates = {};
  var priority = { green: 0, yellow: 1, grey: 2 };
  for (var i = 0; i < 5; i++) {
    var ch = guess[i].toLowerCase();
    var c = colors[i];
    if (!keyStates[ch] || priority[keyStates[ch]] > priority[c]) {
      keyStates[ch] = c;
    }
  }
  for (var ch in keyStates) {
    var color = keyStates[ch];
    var keys = document.querySelectorAll('.key[data-key="' + ch + '"]');
    for (var k = 0; k < keys.length; k++) {
      var el = keys[k];
      if (color === 'green' && !el.classList.contains('green')) {
        el.classList.remove('yellow', 'grey');
        el.classList.add('green');
      } else if (color === 'yellow' && !el.classList.contains('green') && !el.classList.contains('yellow')) {
        el.classList.remove('grey');
        el.classList.add('yellow');
      } else if (color === 'grey' && !el.classList.contains('green') && !el.classList.contains('yellow')) {
        el.classList.add('grey');
      }
    }
  }
}

function saveResult() {
  var info = GAME_DATA[state.lang];
  var result = {
    lang: state.lang,
    lang_name: info.name,
    difficulty: state.difficulty,
    target_word: state.target,
    guess_count: state.guesses.length,
    won: state.won,
    guesses: state.guesses,
    timestamp: new Date().toISOString()
  };
  var results = [];
  try { results = JSON.parse(localStorage.getItem('human-wordle-results') || '[]'); } catch(e) {}
  results.push(result);
  localStorage.setItem('human-wordle-results', JSON.stringify(results));
}

function loadResults() {
  try { return JSON.parse(localStorage.getItem('human-wordle-results') || '[]'); } catch(e) { return []; }
}

function showOverlay(won) {
  if (won) {
    olTitle.textContent = '\uD83C\uDF89 Brilliant!';
    var gt = state.guesses.length === 1 ? 'guess' : 'guesses';
    olMsg.innerHTML = 'You got it in <b>' + state.guesses.length + '</b> ' + gt + '!<br><small>Difficulty: ' + state.difficulty + '</small>';
  } else {
    olTitle.textContent = '\uD83D\uDE14 Better luck next time';
    olMsg.innerHTML = 'The word was: <b>' + state.target + '</b><br><small>Difficulty: ' + state.difficulty + '</small>';
  }
  olBtn.textContent = 'Play Again';
  olBtn.onclick = function() {
    overlayEl.classList.remove('show');
    selectDiff(state.difficulty);
  };
  overlayEl.classList.add('show');
}

function showStats() {
  var results = loadResults();
  var html = '';
  if (results.length === 0) {
    html = '<p style="text-align:center">No games played yet.</p>';
  } else {
    var total = results.length;
    var wins = results.filter(function(r) { return r.won; }).length;
    html += '<div class="stat-total">Total: ' + total + ' | Wins: ' + wins + ' | Win rate: ' + Math.round(wins/total*100) + '%</div>';
    html += '<table class="stat-table"><tr><th>Language</th><th>Played</th><th>Won</th><th>Rate</th></tr>';
    var byLang = {};
    for (var i = 0; i < results.length; i++) {
      var r = results[i];
      if (!byLang[r.lang_name]) byLang[r.lang_name] = { total: 0, wins: 0 };
      byLang[r.lang_name].total++;
      if (r.won) byLang[r.lang_name].wins++;
    }
    for (var name in byLang) {
      var d = byLang[name];
      html += '<tr><td>' + name + '</td><td>' + d.total + '</td><td>' + d.wins + '</td><td>' + Math.round(d.wins/d.total*100) + '%</td></tr>';
    }
    html += '</table>';
  }
  statsCont.innerHTML = html;
  statsOv.classList.add('show');
}

function exportResults() {
  var results = loadResults();
  var blob = new Blob([JSON.stringify(results, null, 2)], { type: 'application/json' });
  var url = URL.createObjectURL(blob);
  var a = document.createElement('a');
  a.href = url;
  a.download = 'human-wordle-results.json';
  a.click();
  URL.revokeObjectURL(url);
}

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add('show');
  setTimeout(function() { toastEl.classList.remove('show'); }, 1800);
}

// Physical keyboard
document.addEventListener('keydown', function(e) {
  if (jaWrap.classList.contains('show')) {
    if (e.key === 'Enter') {
      if (jaInput.value.length >= 5) submitGuess();
    }
    return;
  }
  if (e.key === 'Enter') handleKey('Enter');
  else if (e.key === 'Backspace') handleKey('\u232B');
  else if (/^[a-zA-Z]$/.test(e.key)) handleKey(e.key.toLowerCase());
  else {
    var extras = LANG_EXTRA[state.lang] || [];
    for (var i = 0; i < extras.length; i++) {
      if (e.key === extras[i]) { handleKey(e.key); return; }
    }
  }
});

// Japanese input
jaInput.addEventListener('input', function() {
  var val = jaInput.value;
  for (var c = 0; c < 5; c++) {
    var tile = document.getElementById('tile-' + state.row + '-' + c);
    if (c < val.length) {
      tile.textContent = val[c];
      tile.classList.add('filled');
    } else {
      tile.textContent = '';
      tile.classList.remove('filled');
    }
  }
  state.col = val.length;
});

// Difficulty buttons
document.querySelectorAll('.diff-btn').forEach(function(b) {
  b.onclick = (function(diff) { return function() { selectDiff(diff); }; })(b.dataset.diff);
});

// Stats & Export
document.getElementById('btn-stats').onclick = showStats;
document.getElementById('stats-close').onclick = function() { statsOv.classList.remove('show'); };
statsOv.onclick = function(e) { if (e.target === statsOv) statsOv.classList.remove('show'); };
document.getElementById('btn-export').onclick = exportResults;
overlayEl.onclick = function(e) { if (e.target === overlayEl) overlayEl.classList.remove('show'); };

// LLM replay (llm-replay.js)
document.getElementById('ol-llm-btn').onclick = function() {
  if (window.LLMReplay) {
    overlayEl.classList.remove('show');
    LLMReplay.show(state.lang, state.target);
  }
};

init();
</script>
<script src="llm-replay.js"></script>
</body>
</html>'''

html = html.replace('GAME_DATA_PLACEHOLDER', GAME_DATA_JSON)

import os
for target in ('index.html', os.path.join('templates', 'index.html')):
    with open(target, 'w', encoding='utf-8') as f:
        f.write(html)

print('Written index.html + templates/index.html. Size: {:.1f} KB'.format(len(html.encode('utf-8')) / 1024))
