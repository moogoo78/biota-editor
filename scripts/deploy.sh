#!/usr/bin/env bash
# Deploy one commit of main on the production server.
# GitHub Actions runs it as the forced command of its SSH key, so the commit arrives in
# SSH_ORIGINAL_COMMAND. By hand: scripts/deploy.sh <full commit sha>
set -euo pipefail

# In a function, so bash has read the whole script before git replaces this file.
main() {
  local sha="${SSH_ORIGINAL_COMMAND:-${1:-}}"
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "Expected a full commit sha" >&2; exit 2; }

  cd "$(dirname "${BASH_SOURCE[0]}")/.."
  local dc=(docker compose -f compose.prod.yml -f compose.island.yml)

  git fetch --quiet origin main
  git merge-base --is-ancestor "$sha" origin/main || { echo "$sha is not on main" >&2; exit 2; }
  git merge --ff-only "$sha"   # does nothing if a newer commit is already here

  "${dc[@]}" build

  # The API migrates the database when it starts, so copy it first. Keep the last 5 copies.
  if [ -f data/biotaeditor.sqlite ]; then
    local backup
    backup="biotaeditor.sqlite.deploy-$(date -u +%Y%m%d-%H%M%S)"
    "${dc[@]}" run --rm --no-deps -T api python - "/data/$backup" <<'PY'
import os, sqlite3, sys
os.umask(0o077)
src, dst = sqlite3.connect("/data/biotaeditor.sqlite"), sqlite3.connect(sys.argv[1])
src.backup(dst)
dst.close()
src.close()
PY
    echo "Database copied to data/$backup"
    ls -1 data/biotaeditor.sqlite.deploy-* | sort -r | tail -n +6 | xargs -r rm -f --
  fi

  "${dc[@]}" up -d
  "${dc[@]}" restart web       # nginx keeps the old API container's address otherwise

  for _ in $(seq 30); do
    if "${dc[@]}" exec -T web wget -qO- http://127.0.0.1/api/health; then
      echo; echo "Deployed $(git rev-parse --short HEAD)"
      exit 0
    fi
    sleep 2
  done
  echo "The API is not healthy after the deploy. Last log lines are on the server:" >&2
  echo "  docker compose -f compose.prod.yml -f compose.island.yml logs --tail 50 api" >&2
  exit 1
}
main "$@"
