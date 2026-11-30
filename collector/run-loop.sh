#!/usr/bin/env bash
# Supervisor for the human-word-eval results collector on server-4gpu.
# Keeps the collector + cloudflared quick tunnel alive, and auto-syncs the
# tunnel URL into the GitHub repo (CONFIG.RESULTS_ENDPOINT) when it changes.
#
# Start:  nohup ~/hwe-collector/run-loop.sh >> ~/hwe-collector/supervisor.log 2>&1 &
# Reboot: user crontab entry @reboot runs this script once (see cron file).

set -u
BASE="$HOME/hwe-collector"
PORT=8770
REPO_URL="https://github.com/M4t1ss/human-word-eval"
REPO_DIR="$HOME/hwe-repo"
cd "$BASE" || exit 1

alive() {  # alive <pidfile>
  [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null
}

ensure_collector() {
  if ! alive "$BASE/collector.pid"; then
    nohup python3 "$BASE/server.py" "$BASE/data" >> "$BASE/collector.log" 2>&1 &
    echo $! > "$BASE/collector.pid"
    echo "$(date -Is) started collector (pid $!)"
  fi
}

ensure_tunnel() {
  if ! alive "$BASE/tunnel.pid"; then
    nohup cloudflared tunnel --url "http://127.0.0.1:$PORT" --no-autoupdate \
      >> "$BASE/tunnel.log" 2>&1 &
    echo $! > "$BASE/tunnel.pid"
    echo "$(date -Is) started cloudflared (pid $!)"
  fi
}

current_url() {
  # latest trycloudflare URL in the tunnel log
  grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$BASE/tunnel.log" 2>/dev/null | tail -1
}

ensure_repo() {
  [ -f "$REPO_DIR/templates/index.html" ] || {
    git clone --depth 1 "$REPO_URL" "$REPO_DIR" >/dev/null 2>&1 || return 1
    (cd "$REPO_DIR" && git config user.name "collector-sync" && \
     git config user.email "collector@users.noreply.github.com")
  }
  return 0
}

sync_results() {
  # append collector results not yet pushed, tracking the last-synced line
  # in a marker so collector restarts/resets can never desync or double-count
  local src="$BASE/data/human-results.jsonl"
  [ -f "$src" ] || return 0
  ensure_repo || return 0
  cd "$REPO_DIR" || return 0
  git pull --quiet 2>/dev/null || true
  local synced want
  synced=$(cat "$BASE/results-synced" 2>/dev/null || echo 0)
  want=$(wc -l < "$src")
  if [ "$want" -gt "$synced" ]; then
    tail -n +"$((synced + 1))" "$src" >> human-results.jsonl
    git add human-results.jsonl
    git commit -q -m "Sync human results from collector" 2>/dev/null || { return 0; }
    git push 2>/dev/null || { echo "$(date -Is) results push failed (retry next cycle)"; return 0; }
    echo "$want" > "$BASE/results-synced"
    echo "$(date -Is) synced results ($synced -> $want)"
  fi
}

# sync_repo now relies on ensure_repo for the clone/identity setup
sync_repo() {
  local url="$1"
  [ -z "$url" ] && return 0
  ensure_repo || return 0
  cd "$REPO_DIR" || return 0
  git pull --quiet 2>/dev/null || true
  if grep -q "RESULTS_ENDPOINT: \'$url\'" templates/index.html 2>/dev/null; then
    return 0
  fi
  python3 - "$url" <<'PYEOF'
import io, re, sys
url = sys.argv[1]
p = "templates/index.html"
s = io.open(p, encoding="utf-8").read()
s2 = re.sub(r"RESULTS_ENDPOINT: '[^']*'", "RESULTS_ENDPOINT: '" + url + "'", s, count=1)
if s2 != s:
    io.open(p, "w", encoding="utf-8").write(s2)
PYEOF
  python3 gen_html.py >/dev/null 2>&1
  git add templates/index.html index.html 2>/dev/null
  git commit -q -m "Auto: point results collector at $url" 2>/dev/null || return 0
  git push 2>/dev/null || { echo "$(date -Is) push failed (will retry next cycle)"; return 0; }
  echo "$(date -Is) synced repo -> $url"
}

CYCLE=0
while true; do
  ensure_collector
  ensure_tunnel
  url="$(current_url)"
  if [ -n "$url" ] && [ "$(cat "$BASE/last-url" 2>/dev/null)" != "$url" ]; then
    # wait a moment for the tunnel to be fully up
    sleep 5
    sync_repo "$url" && echo "$url" > "$BASE/last-url"
  fi
  # results sync every 30 cycles (~30 min)
  CYCLE=$((CYCLE + 1))
  [ $((CYCLE % 30)) -eq 0 ] && sync_results
  sleep 60
done
