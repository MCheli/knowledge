# Knowledge

A self-hosted reader for Mark's Markdown notes vault (people, places, projects, systems, diary),
served at knowledge.markcheli.com. The vault stays the source of truth: the app mounts it
read-only, indexes it into SQLite on start, keeps the index live with a file watcher, and serves a
mobile-first web app plus a JSON API on top.

- **Backend:** FastAPI (Python 3.11+), SQLite (FTS5), markdown-it-py, watchfiles
- **Frontend:** Vue 3, Vite, Tailwind, Pinia; installable Home Screen web app
- **Packaging:** one Docker image that serves the SPA from `/app/static` and the API under `/api`
  on port 8000, with `GET /api/health` as the healthcheck
- **CI:** GitHub Actions (`ci.yml`) lints, tests and builds the image; `release.yml` publishes
  `ghcr.io/mcheli/knowledge:latest` and `:<sha>` after CI passes on `main`

## Run locally

Backend (from the repo root):

```sh
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cp .env.example .env            # points at the fixture vault, dev login on
cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000
```

Frontend (second terminal; proxies `/api` to port 8000):

```sh
cd frontend && npm ci && npm run dev
```

Open http://localhost:5173, sign in with the dev login as the owner email from `.env`.

Checks: `ruff check . && black --check . && pytest` in `backend/`;
`npm run lint && npm run format:check && npm test && npm run build` in `frontend/`.

To index your own vault locally, set `KNOWLEDGE_VAULT_PATH` to its folder; the app never writes
to it.

## Docker

```sh
docker build -t knowledge .
docker run --rm -p 8000:8000 \
  -v /path/to/vault:/vault:ro -v knowledge-data:/data \
  --env-file .env knowledge
```

The container runs as uid 1000, reads `/vault` and writes only to `/data`.

## Environment variables

All variables use the `KNOWLEDGE_` prefix; see `.env.example`.

| Variable | Purpose |
| --- | --- |
| `KNOWLEDGE_ENV` | `development` or `production`. Production refuses to start with default secrets or the dev login on. |
| `KNOWLEDGE_VAULT_PATH` | The notes vault folder (read-only), `/vault` in Docker. |
| `KNOWLEDGE_DATA_DIR` | Writable folder for `index.sqlite` and `app.sqlite`, `/data` in Docker. |
| `KNOWLEDGE_PUBLIC_URL` | The origin users reach the app at. |
| `KNOWLEDGE_GOOGLE_CLIENT_ID` / `_SECRET` / `_REDIRECT_URI` | Google sign-in (Authlib). |
| `KNOWLEDGE_JWT_SECRET` | Signs the httpOnly session cookie. `openssl rand -hex 32`. |
| `KNOWLEDGE_COOKIE_SECURE` | `true` behind HTTPS. |
| `KNOWLEDGE_API_KEY_PEPPER` | HMAC pepper for `kn_` API keys. |
| `KNOWLEDGE_OWNER_EMAIL` | The owner: sees everything, manages users, grants and keys. |
| `KNOWLEDGE_ALLOWED_EMAILS` | Comma list of extra Google accounts allowed to sign in (as viewers). |
| `KNOWLEDGE_BASIC_MEMORY_URL` | Reserved for the editor (unused by the reader). |
| `KNOWLEDGE_DEV_LOGIN` | `1` enables `POST /api/auth/dev-login` outside production only. |
| `KNOWLEDGE_ALLOWED_ORIGINS` | CORS origins, comma-separated. |
| `KNOWLEDGE_WATCH` | `false` disables the file watcher (tests). |
| `KNOWLEDGE_AMBIENT_FRAME_ANCESTORS` | Origins allowed to embed `/ambient` in a frame (the ambient display kiosk), comma-separated. Empty keeps every page unframeable. |

## Access model

- **owner**: everything, plus the Users page (allowlist, roles, grants, API keys, ambient scope).
- **editor** and **viewer**: default-deny. They see only the maps and folders the owner grants
  them, in every endpoint (notes, search, graph, backlinks, explore, diary, maps, facets).
- **API keys** (`kn_...`) carry a scope. The `ambient` scope is read-only graph and note summaries
  limited to the ambient scope the owner sets (default: `knowledge/` and `maps/`, excluding notes
  in the Health, Money and Documents maps).

## API

All endpoints are scoped by the caller's access. Details per endpoint live in the code and in
`docs/api-graph.md` for the graph contract.

| Endpoint | What |
| --- | --- |
| `GET /api/health` | Liveness and index status |
| `/api/auth/*` | Google login/callback, logout, config, dev login |
| `GET /api/me` | The signed-in user, role and scope |
| `GET /api/notes/{path}` | Rendered body, front matter, relations, observations, Bases views, outgoing links |
| `GET /api/notes/{path}/backlinks` | Notes linking here, with a context snippet |
| `GET /api/search?q=` | FTS5 search, ranked, title/alias boosted |
| `GET /api/facets` | Counts by type, map, tag, status, year |
| `GET /api/explore` | Filtered listing and co-mentions |
| `GET /api/maps`, `GET /api/maps/{name}` | Maps and the notes in them |
| `GET /api/diary/calendar?year=`, `/api/diary/{date}`, `/api/diary/on-this-day?date=` | Diary |
| `GET /api/recent` | Recently changed notes |
| `GET /api/graph`, `GET/PUT /api/graph/layout` | Graph nodes/edges and saved 3D layout |
| `/api/users/*`, `/api/api-keys`, `/api/access-requests` | Owner administration |

## What the reader does

- **Home**: search with typeahead, On this day, map tiles, recently changed notes.
- **Note page**: property chips, the rendered body with in-app wikilinks (callouts, task lists,
  tables, code), Bases views rendered natively (the diary timeline with the mention sentence,
  sortable/filterable map tables; anything else shows the raw YAML), relations as grouped cards,
  observations by category, outgoing links and backlinks with context.
- **Maps**: the curated content as written, then the automatic member table.
- **Diary**: year heat map, day view with prev/next and swipe, month and year summaries, chips
  for the notes linked that day, On this day.
- **Explore**: facet filters and the co-mentions picker (diary days that mention several notes
  together, and what else those days mention).
- **⌘K** command palette, hover previews on desktop, tap-and-hold previews on phones, dark and
  light themes, installable on an iPhone Home Screen.
- **Users** (owner): allowlist, roles, grants, access requests, API keys, ambient scope, index
  rebuild. `/drift` and `/ambient` are placeholders for the 3D graph and the ambient display.

The index rebuilds fully on start (about 3 s for 3,000 notes) and again, debounced, whenever
the vault changes; renames and bulk syncs therefore need no special handling.

## Layout

```
backend/        FastAPI app (app/), tests (tests/)
frontend/       Vue app
tests/fixtures/vault   Synthetic vault used by tests and the CI smoke test
docker/         entrypoint
docs/           API contracts for the other sessions (3D graph, editor, deploy)
```
