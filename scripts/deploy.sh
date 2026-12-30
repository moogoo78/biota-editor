#!/usr/bin/env bash
# Deploy one commit of main on the production server.
# GitHub Actions runs it as the forced command of its SSH key: the commit arrives in
# SSH_ORIGINAL_COMMAND and the built images (docker save | gzip) on stdin.
set -euo pipefail

# In a function, so bash has read the whole script before git replaces this file.
main() {
  local sha="${SSH_ORIGINAL_COMMAND:-${1:-}}"
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "Expected a full commit sha" >&2; exit 2; }

  cd "$(dirname "${BASH_SOURCE[0]}")/.."
  local docker=(sudo -n docker)
  local dc=("${docker[@]}" compose -f compose.prod.yml -f compose.biota.yml)
  local images=(biota-editor-api biota-editor-web)

  # A full disk would also stop SQLite from writing.
  local free_mb
  free_mb=$(df -Pm . | awk 'NR==2 {print $4}')
  [ "$free_mb" -ge 600 ] || { echo "Only ${free_mb} MB of disk free, need 600" >&2; exit 1; }

  git fetch --quiet origin main
  git merge-base --is-ancestor "$sha" origin/main || { echo "$sha is not on main" >&2; exit 2; }
  git merge --ff-only "$sha"
  [ "$(git rev-parse HEAD)" = "$sha" ] || { echo "A newer commit is already here" >&2; exit 1; }

  local old new
  old=$("${docker[@]}" image inspect --format '{{.Id}}' "${images[@]}" 2>/dev/null || true)
  gzip -dc | "${docker[@]}" load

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
    # shellcheck disable=SC2012  # our own names, no odd characters
    ls -1 data/biotaeditor.sqlite.deploy-* | sort -r | tail -n +6 | xargs -r rm -f --
  fi

  "${dc[@]}" up -d --no-build
  "${dc[@]}" restart web       # nginx keeps the old API container's address otherwise

  for _ in $(seq 30); do
    if "${dc[@]}" exec -T web wget -qO- http://127.0.0.1/api/health </dev/null; then
      echo; echo "Deployed $sha"
      # Free the disk used by the images this deploy replaced.
      new=$("${docker[@]}" image inspect --format '{{.Id}}' "${images[@]}")
      for id in $old; do
        grep -qxF "$id" <<<"$new" || "${docker[@]}" rmi "$id" || true
      done
      exit 0
    fi
    sleep 2
  done
  echo "The API is not healthy after the deploy. See its log on the server:" >&2
  echo "  sudo docker compose -f compose.prod.yml -f compose.biota.yml logs --tail 50 api" >&2
  exit 1
}
main "$@"
