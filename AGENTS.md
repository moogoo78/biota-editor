# AGENTS.md

Guidance for coding agents working in this repository. Humans: start with README.md.

## What this is

BiotaEditor turns a checklist ("namespace") published in TaiCOL nametool into a publication.
Authors pick voucher specimens from ISLAND (tbia-specimen-annotation) and photos from
iNaturalist / TaiEOL, edit the text, write identification keys, then export DOCX / PDF / JSON
or publish the checklist as a public web guide. It replaces the old Flask app in `../biota`;
the export renderers were ported from there.

- `backend/`: FastAPI + SQLAlchemy 2 + Alembic, SQLite (`data/biotaeditor.sqlite`).
- `frontend/`: React 18 + Vite + TypeScript, TanStack Query, react-i18next. No UI library.

## Run everything in Docker

Never install Python or Node dependencies on the host.

```bash
docker compose up -d --build                       # web http://localhost:5180 · API http://localhost:8100/docs
docker compose exec api python -m app.cli createuser you@example.org 'password'
docker compose exec web sh -c 'npx tsc -b'         # frontend type-check (no linter, no frontend tests)
docker build --target dev -t biotaeditor-api-dev backend && docker run --rm biotaeditor-api-dev python -m pytest -q
docker compose exec api alembic revision --autogenerate -m "publication foo"   # then review the file
```

Migrations run automatically at API start (`alembic upgrade head`). `env.py` uses
`render_as_batch=True` because SQLite can't `ALTER` most things. Give new non-null columns a
`server_default`.

## Layout

| Path | What |
|---|---|
| `backend/app/api/` | routers: `auth`, `hooks` (nametool webhook), `publications`, `items`, `keys`, `export`, `public` |
| `backend/app/api/deps.py` | `get_pub` / `get_item` (ownership checks), `upstream()` → 502, response builders |
| `backend/app/api/public.py` | unauthenticated `/api/public/*` for published checklists; own schemas on purpose |
| `backend/app/ingest.py` | `import_namespace` / `apply_namespace`: upsert a TaiCOL payload by `name_id` |
| `backend/app/sources/` | one module per upstream (`taicol`, `tbia`, `inat`, `taieol`) over `http.get_json` |
| `backend/app/export/` | DOCX / PDF renderers and bundled fonts |
| `backend/tests/` | pytest; `conftest.py` fixtures mock TaiCOL (`taicol_ok`) and use a throwaway SQLite |
| `frontend/src/pages/` | `Landing`, `Login`, `Publications`, `Editor`, `Public` |
| `frontend/src/i18n/{en,zh}.ts` | all UI text; `zh.ts` is typed as `Dict` from `en.ts` |
| `frontend/src/styles.css` | the only stylesheet; design tokens at the top |

Routes in `App.tsx`: `/checklist/:pubId[/:itemId]` is public. Signed out, `/` shows the landing
page and any other path shows the login form without changing the URL, so a deep link opens
after sign-in. Signed in, `/` lists publications and `/p/:pubId[/i/:itemId]` is the editor.

## Rules that are easy to break

- **Syncs must not overwrite the author's work.** A TaiCOL sync upserts items by `name_id`.
  It keeps picked specimens and images, and leaves alone anything listed in `edited_fields`
  (on `Item` for texts, on `Publication` for `title`, `author`, `literatures`, `order`). When
  you make a new field editable, mark it edited on save, skip it in `apply_namespace`, offer
  "Revert to TaiCOL", and add a test in `test_ingest.py`.
- **Ownership comes from TaiCOL, by email.** `taicol.available_namespaces(email)` calls
  `/user/namespace`, and it needs `TAICOL_TOKEN` like `/biota` does (without it TaiCOL answers
  403 "Incorrect token"). `TAICOL_SKIP_OWNERSHIP=true` is for local dev only.
- **Every outbound call goes through `sources/http.get_json`.** It sets the user agent,
  timeout and TTL cache, and raises `UpstreamError`. Routers turn that into a 502 with
  `upstream(e)`. Don't call httpx directly from a router.
- **Public endpoints expose only reader-facing fields.** Add to the `Public*` schemas in
  `api/public.py`, never reuse editor schemas there. Images without an open licence stay out
  (`is_open_license`).
- **Checklists limited to Academia Sinica** (`Publication.web_access`) are checked in the API, by
  address (`network.py`, `SINICA_NETWORKS`). Every new `/api/public/*` endpoint must go through
  `_published` or `may_read`. The address comes from `X-Forwarded-For`, so the proxy in front must
  drop what clients send there, as Caddy does by default.
- **ISLAND specimen search stays inside the checklist's kingdom.** It still keeps records with
  no kingdom (`tbia.py`).
- **Passwords:** new hashes are bcrypt. Hashes imported from the old Biota app are werkzeug
  `scrypt:` and are upgraded to bcrypt on the next successful login (`auth.py`). Keep both
  paths.
- **UI text goes through i18n, in both languages.** Add every key to `en.ts` and `zh.ts`.
  The type-check fails if `zh.ts` misses one.
- **Styling:** reuse the tokens and classes in `styles.css` (Sparkle Design tokens, SmartHR-style
  layout; see the header comment). Use the `Icon` component, not emoji. No CSS framework.

## Before calling a change done

- Backend change: the pytest suite passes. Add tests for new behaviour, mocking upstreams.
- Frontend change: `npx tsc -b` passes, and you have looked at the page rendered (headless
  Chromium in Docker works when no browser is available).

## Commits

Conventional prefix, then what the user gets, in plain words:
`feat: keep an edited literature list through TaiCOL syncs`. The body says why and what
changed in behaviour. Commit only when asked.

## Production

https://biota.biodiv.tw runs from `~/biota-editor` on the ssh host `biota`, with its own Caddy for
TLS. It moved there from `island` on 2026-12-30; the stopped copy on `island` is not production.
Docker needs `sudo` on `biota`. The box has under 1 GB of RAM and little free disk, so never build
images on it.

**A push to `main` deploys** once CI passes (`.github/workflows/ci.yml` → `scripts/deploy.sh`; setup
in README.md, "CI/CD"). So pushing or merging to `main` needs the same explicit request as a deploy.
To deploy again without a new commit, re-run the workflow's deploy job.

`compose.biota.yml` and `Caddyfile.biota` exist only on the server. The prod database is the SQLite file in `~/biota-editor/data/`: copy it before
any manual data change. Deploy only when asked.
