# CLAUDE.md

@AGENTS.md

## Claude Code specifics

- **Seeing the UI.** The Chrome extension is usually not connected here. Screenshot the dev
  server with headless Chromium in Docker instead
  (`mcr.microsoft.com/playwright:v1.48.2-jammy`, `--network host`, `npm i playwright@1.48.2`).
  To get past the login, mint a token in the api container with `app.auth.create_token(user)`
  and set it in localStorage under `biotaeditor.token`. The language lives in
  `biotaeditor.lang` (`zh` / `en`). Keep scripts and images in the scratchpad, and delete
  tokens and any temporary local users afterwards.
- **Namespace lists in local dev.** The local dev user owns no TaiCOL namespaces, so
  `/api/namespaces/available` returns `[]` for it. Use a test with mocked `taicol` functions
  rather than a real account.
- **Production is outward-facing.** Restarting, rebuilding or changing data on `island` needs
  an explicit request each time. Read prod data through the app's own ORM inside the api
  container (`docker compose ... exec -T api python -` with a script on stdin), and copy the
  SQLite file before any write.
- **`/trello-done`** (in `.claude/skills/`) logs recent commits as cards on the team's Trello
  board. Only run it when asked.
- Commit messages end with the `Co-Authored-By` line the session provides.
