# Knowledge

A self-hosted reader and editor for Mark's Markdown notes vault (people, places, projects,
systems, diary), served at knowledge.markcheli.com. The vault stays the source of truth: the app
mounts it read-only, indexes it into SQLite on start, keeps the index live with a file watcher,
and serves a mobile-first web app plus a JSON API on top. Edits never touch the files directly:
every save is a call to basic-memory, the one tool that writes the vault (see
[Editing](#editing-how-a-save-works)).

- **Backend:** FastAPI (Python 3.11+), SQLite (FTS5), markdown-it-py, watchfiles, the `mcp`
  client for basic-memory
- **Frontend:** Vue 3, Vite, Tailwind, Pinia; installable Home Screen web app
- **Packaging:** one Docker image that serves the SPA from `/app/static` and the API under `/api`
  on port 8000, with `GET /api/health` as the healthcheck
- **CI:** GitHub Actions (`ci.yml`) lints, tests and builds the image; `release.yml` publishes
  `ghcr.io/mcheli/knowledge:latest` and `:<sha>` after CI passes on `main`

## Run locally

Needs [uv](https://docs.astral.sh/uv/) (it fetches Python 3.11.18, pinned in
`backend/.python-version`), Node 24.24.0 (`frontend/.nvmrc`) and pnpm 10 (`corepack enable`
picks up the version in `frontend/package.json`). From the repo root:

```sh
make setup                      # uv sync (backend/.venv) + pnpm install (frontend/node_modules)
cp .env.example .env            # points at the fixture vault, dev login on
make dev                        # backend on :8000 and the Vite dev server on :5173
```

`make dev-backend` and `make dev-frontend` run either half alone (the dev server proxies `/api`
to port 8000). Open http://localhost:5173, sign in with the dev login as the owner email from
`.env`.

Checks: `make test` runs the vendored-code check, ruff, black, prettier, ESLint, pytest and
vitest (`uv run pytest` in `backend/`, `pnpm test` in `frontend/` for one side); `make build`
builds the frontend and checks the bundle. The backend tests set their own environment, so run
them without a `.env` in the repo root. Phone-width end-to-end checks (Playwright as an iPhone
on WebKit and Chromium, against the built frontend served by the backend):
`pnpm exec playwright install webkit chromium` in `frontend/` once, then `make e2e` (it sets
`E2E_PYTHON` to `backend/.venv/bin/python`).

Python libraries are locked in `backend/uv.lock` (ranges in `backend/pyproject.toml`; test and
lint tools in its `dev` group, which the image leaves out): change one with
`uv add 'name>=x,<y'` or `uv lock --upgrade-package name` in `backend/`. Frontend packages are
locked in `frontend/pnpm-lock.yaml` (`pnpm add`, `pnpm update`).

To index your own vault locally, set `KNOWLEDGE_VAULT_PATH` to its folder; the app never writes
to it. To try the editor locally, run a basic-memory 1.0.0 or 1.1.0 whose project points at the same
folder (`basic-memory mcp --transport streamable-http --port 8765 --project <name>`) and set
`KNOWLEDGE_BASIC_MEMORY_URL=http://127.0.0.1:8765/mcp` and `KNOWLEDGE_BASIC_MEMORY_PROJECT`.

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
| `KNOWLEDGE_BASIC_MEMORY_URL` | basic-memory's MCP endpoint (streamable HTTP), e.g. `http://basic-memory.basic-memory.svc.cluster.local:8000/mcp` in k3s. Empty turns the editor off: every write answers 503. |
| `KNOWLEDGE_BASIC_MEMORY_PROJECT` | The basic-memory project holding the vault (default `main`). Its root must be the folder mounted at `KNOWLEDGE_VAULT_PATH`, so note paths mean the same thing on both sides. |
| `KNOWLEDGE_BASIC_MEMORY_TIMEOUT_SECONDS` | Timeout for one MCP tool call (default 30). |
| `KNOWLEDGE_SAVE_SETTLE_SECONDS` | How long a save waits for basic-memory's write to appear in the vault before reindexing (default 5). |
| `KNOWLEDGE_DEV_LOGIN` | `1` enables `POST /api/auth/dev-login` outside production only. |
| `KNOWLEDGE_ALLOWED_ORIGINS` | CORS origins, comma-separated. |
| `KNOWLEDGE_WATCH` | `false` disables the file watcher (tests). |
| `KNOWLEDGE_AMBIENT_FRAME_ANCESTORS` | Origins allowed to embed `/ambient` in a frame (the ambient display kiosk), comma-separated. Empty keeps every page unframeable. |
| `KNOWLEDGE_RAW_DIR` | The raw dumps folder, mounted read-only (e.g. `/raw`). The owner's session sees it in the Raw area (`/raw`: folder browser, file viewer, house-transcript calendar, on-demand grep; `/raw?path=<folder or file>` is the shareable link to either, and the viewer has Copy link); everyone else, and every API key, gets 404. It is never indexed. Unset or missing hides the area. |
| `KNOWLEDGE_RAW_WORK_DIR` | The work laptop's raw dumps, a second read-only mount (e.g. `/raw-work`; Docker can't nest it inside the read-only `/raw`). The Raw area shows it as one more top-level folder, `work-laptop`, with the same rules as the main root: owner's session only, 404 for everyone else and every API key, read-only, no path or symlink may leave it, hidden entries refused, never indexed. Browsing, the viewer, Download and the Raw search cover both roots. The mount takes precedence: a real `work-laptop` folder inside `KNOWLEDGE_RAW_DIR` is then hidden and never served, not even through a symlink. Unset or missing leaves the entry out (a real `raw/work-laptop` folder is then an ordinary folder). It needs `KNOWLEDGE_RAW_DIR`: on its own it does not open the area. |
| `KNOWLEDGE_AMBIENT_MODE` | The `/ambient` page's default fly-through mode (`flythrough`, `wander`, `orbit`, `hubhop`, `spiral`, `comet`, `linkwalk`, `still`). A `#mode=` in the page URL overrides it. Empty means `wander`. |
| `KNOWLEDGE_DEMO_MODE` | `true` makes this deployment the public demo (see [Public demo](#public-demo)). |
| `KNOWLEDGE_DEMO_URL` | On the real deployment, the demo's URL: the login page links to it. |
| `KNOWLEDGE_MCP_ENABLED` | Serve the Notes MCP connector at `/mcp` (default true; see below). |
| `KNOWLEDGE_MCP_AGENT_KEY_SHA256` | sha256 hex of the agent key that may call `/mcp` as a Bearer token, acting as the owner (calls logged as caller `agent`). Unset: that key is off. |
| `KNOWLEDGE_MCP_POD_KEY_SHA256` | sha256 hex of the second service key, for the Claude Code pods on the home k3s cluster: also a Bearer token acting as the owner, with the same scope as the owner's OAuth grant; its calls are logged as caller `agent-pod`. Unset: that key is off. With both keys unset only OAuth sign-ins work. |
| `FORWARDED_ALLOW_IPS` | Read by uvicorn (`--proxy-headers`): addresses whose `X-Forwarded-*` headers are trusted, i.e. the edge nginx (in k3s the pod network, `10.42.0.0/16`). Default `127.0.0.1`. |

## Public demo

https://knowledge-demo.markcheli.com runs the same image with `KNOWLEDGE_DEMO_MODE=true`, like
the Tallied, Tasks and Cookbook demos. Visitors press **Enter the demo** and are signed in as
Claudius Banks, a made-up software engineer (the same persona as the other demos), who owns a
generated vault: about 30 linked knowledge notes, 13 maps, about 70 diary days ending
yesterday with month and year summaries, `01-about-me`, `02-systems` and a template
(`backend/app/services/demo_seed.py`). Browsing, search, Drift, links and the editor all work.

- **Its own vault and data.** On every start the entrypoint runs
  `python -m app.services.demo_seed --reset`, which wipes and regenerates the vault at
  `KNOWLEDGE_VAULT_PATH` (which must be inside `KNOWLEDGE_DATA_DIR`, the demo's own volume) and
  deletes the app database, so the nightly restart forgets every visitor's edit. It refuses to
  wipe a folder that lacks the seed's `.knowledge-demo` marker.
- **Saves go to the sandbox, not basic-memory.** In demo mode the editor's writes go to
  `app.demo.SandboxWriter`, which writes straight into the generated vault (it refuses any vault
  without the marker) and caps a note at 100 KB, the vault at 1,000 notes and 20 MB.
- **Fails closed.** Startup refuses Google sign-in, the dev login, an owner or allowlist,
  basic-memory, a raw folder, a vault outside the data dir, an unmarked vault and any app user who
  isn't a `@knowledge.dev` persona.
- **Only reading and editing write.** A middleware refuses every POST/PUT/PATCH/DELETE except
  demo sign-in, sign-out, the three editor writes and the Drift layout: users, grants, API keys,
  access requests and admin actions answer 403. The Users page and the Raw area are hidden.
- **Try it locally:** `make build`, then `uv run --project backend python scripts/demo_server.py 8792`.
  `frontend/tests/e2e/demo.e2e.js` drives it (skipped in the normal e2e run; set `E2E_DEMO=1`
  and `E2E_BASE_URL`). `uv run --project backend python scripts/make_demo_vault.py --out <empty dir>`
  writes just the vault.

## Notes MCP connector (`/mcp`)

A claude.ai custom connector, `https://knowledge.markcheli.com/mcp` (`backend/app/connector/`).
It took over the notes tools of the retired homelab-mcp connector, with the same names,
parameters and descriptions:

- `notes_search`, `notes_read`, `notes_list`, `notes_find`, `notes_context`, `notes_recent`,
  `notes_write`, `notes_edit`: forwarded to basic-memory (`KNOWLEDGE_BASIC_MEMORY_URL`) with the
  project pinned, only those eight upstream tools, writes refused outside the vault or under
  `templates/`, nothing deleted or moved. `notes_recent` calls `bm_recent` (basic-memory 1.1.0)
  and falls back to 1.0.0's `bm_project(command="recent")` when the server doesn't offer it;
  the other seven tools are the same in both releases.
- `raw_list`, `raw_find`, `raw_read`, `raw_search`: read-only over the raw dumps
  (`KNOWLEDGE_RAW_DIR` plus `KNOWLEDGE_RAW_WORK_DIR` as `work-laptop`, the same path rules as the
  Raw area), replacing the Seafile tools for `05-raw`. Paths are relative to the raw folder; a
  leading `05-raw/` is accepted. Reads are capped at 2 MB and paged.
- `template_list`, `template_read`: the vault's `templates/` (basic-memory doesn't index it).

Sign-in is OAuth 2.1 through the vendored [mcp_oauth](https://github.com/MCheli/mcp-oauth)
module (`backend/app/vendor/mcp_oauth`, never edited here; CI runs its `check_vendored.py`).
Google returns to the app's existing `/api/auth/google/callback`, which hands MCP sign-ins to
`handle_google_callback_if_mcp` before Authlib sees them. Only `KNOWLEDGE_ALLOWED_EMAILS` and
`KNOWLEDGE_OWNER_EMAIL` get a token (not the in-app allowlist); the app's own `kn_...` API keys
are not accepted on `/mcp`. Its tables live in `app.sqlite` as `mcp_oauth_*`. The public demo
(`KNOWLEDGE_DEMO_MODE=true`) never mounts it.

Two service keys can stand in for a sign-in, each configured as its sha256 hex only and each
acting as the owner: the agent key (`KNOWLEDGE_MCP_AGENT_KEY_SHA256`) and the k3s Claude Code
pods' key (`KNOWLEDGE_MCP_POD_KEY_SHA256`). The connector keeps no audit table and basic-memory
records no author, so every tool call is logged at INFO on the `knowledge.connector.calls`
logger with its caller, never the token or the arguments: `mcp tool notes_write called by
agent-pod` (or `agent`, or the signed-in email; `backend/app/connector/caller.py`).

## Access model

- **owner**: everything, plus the Users page (allowlist, roles, grants, API keys, ambient scope).
- **editor** and **viewer**: default-deny. They see only the maps and folders the owner grants
  them, in every endpoint (notes, search, graph, backlinks, explore, diary, maps, facets).
- **Writing**: the owner may edit any note; an editor may edit, create and append to notes their
  grants cover (a folder grant covers the folder, a map grant covers notes whose `categories`
  include that map, and a new note must land inside one of them). Viewers and API keys never
  write. Templates (`templates/`) are copied, never edited through the app.
- **API keys** (`kn_...`) carry a scope. The `ambient` scope is read-only graph and note summaries
  limited to the ambient scope the owner sets (default: `knowledge/` and `maps/`, excluding notes
  in the Health, Money and Documents maps).
- **Map names**: wherever a name is matched to a map (a note's `categories`, member counts, map
  pages, the Explore and Drift map filters, grants, the ambient scope's maps and excluded maps)
  it is resolved through one function (`backend/app/vault/maps.py`) that accepts the map's file
  name, title, first heading and aliases, each with or without a trailing " Hub", case-
  insensitively. So `maps/People Hub.md` is still "People" to the notes and to a grant, and a note
  naming both forms counts once. The index stores the resolved title (`note_maps`) and the lookup
  table (`map_names`); scoping resolves configured names with a subquery.
- **Edit access requests**: a viewer asks from the Request access page; the owner sees the open
  requests on the Users page and approves (the user becomes an editor and gets one grant) or
  dismisses them. (Pushing a notification to ntfy when a request arrives is still a TODO.)

## Editing: how a save works

The vault mount is read-only and the app never opens a note for writing.
[basic-memory](https://github.com/basicmachines-co/basic-memory) (1.0.0 or 1.1.0,
`ghcr.io/basicmachines-co/basic-memory`) owns the files; the app talks to its MCP server over streamable HTTP with the official `mcp`
Python client (`backend/app/services/basic_memory.py`), one short session per call, every call
carrying `project=KNOWLEDGE_BASIC_MEMORY_PROJECT` and `output_format="json"`.

| App action | basic-memory tool | Call |
| --- | --- | --- |
| Save a note (`PUT /api/notes/{path}`) | `bm_write` | `identifier=<vault path>`, `content=<whole file>`, `overwrite=true` |
| New note (`POST /api/notes`) | `bm_write` | `identifier=<folder>/<title>.md`, `content=<filled template>`, `overwrite=false` (an existing note is a 409) |
| Append to a note (`POST /api/notes/{path}/append`) | `bm_edit` | `command="append"`, `content=...` |
| Append to a section | `bm_edit` | `command="replace_section"`, `section=<heading>`, `replace_subsections=false`, `content=<old section body + new lines>` |
| Diagnostics | `bm_read` | `include_content=false` (metadata and checksum) |

A save goes through these steps (`backend/app/routers/editor.py`, `services/editor.py`):

1. **Permission.** The note must be visible to the caller and `can_write` must hold (owner, or
   an editor whose grants cover the path or the note's maps). A save that would change the
   note's `categories` so that it leaves the editor's grants is refused (403).
2. **Optimistic concurrency.** The client sends `base_hash`, the sha256 of the text it loaded
   from `GET /api/notes/{path}/raw`. The file is read fresh from the vault; if its hash differs
   the answer is `409 {"detail": {"code": "conflict", "current": {text, hash, front_matter,
   body}}}` and the UI shows the merge view. Nothing is written.
3. **Compose.** The client sends `front_matter` (an object) and/or `body`, or the whole `text`.
   Unchanged front matter keeps its original YAML text; changed front matter is dumped with keys
   in order. A save identical to the file is a no-op (`unchanged: true`).
4. **Write.** `bm_write(..., overwrite=true)`. basic-memory re-serialises the front matter and
   adds a `permalink`, so the file that lands differs slightly from what was sent; the response
   therefore reports the text and hash as they are on disk afterwards.
5. **Land and reindex.** basic-memory accepts a write and materialises the file a moment later.
   The app polls the vault for up to `KNOWLEDGE_SAVE_SETTLE_SECONDS` until the file changes
   (`settled: false` in the response if it did not), then rebuilds the index (a full rebuild,
   seconds) so the reader shows the new content at once. The file watcher would catch the change
   too; the explicit rebuild just makes the response coherent.

basic-memory's refusals come back as tool errors with a code and are mapped: `NOT_FOUND` 404,
`ALREADY_EXISTS` and `REVISION_CONFLICT` 409, `INVALID_ARGUMENTS`/`UNSUPPORTED` 422, `LOCKED`
423, an unreachable server 503, an unknown outcome 502. The detail always carries
`{"code", "message", "source": "basic-memory"}`.

New notes take their front matter from the vault's `templates/` folder: the template named after
the folder (`templates/knowledge.md` for `knowledge/`), else one named after the type, else one
whose `type: a | b | c` options include the type. `a | b | c` fields take the chosen type or the
first option, `YYYY-MM-DD` becomes today, `Note Title` becomes the title, placeholder list items
(`[[Map]]`, `type-tag`, `Nickname`) are replaced by the chosen maps and type, and placeholder body
lines (`- [category] fact`, `- related_to [[Target]]`) are dropped. Without a fitting template
the note gets `title`, `type`, `categories` and `updated`.

Tests run against a fake basic-memory (`backend/tests/fake_basic_memory.py`): a real MCP server
(the `mcp` package's `MCPServer` over streamable HTTP) implementing `bm_write`, `bm_edit` and
`bm_read` with basic-memory 1.0.0's semantics, writing into a scratch copy of the fixture vault.
Nothing in the test suite ever reaches a real basic-memory or a real vault.

## API

All endpoints are scoped by the caller's access. Details per endpoint live in the code and in
`docs/api-graph.md` for the graph contract.

| Endpoint | What |
| --- | --- |
| `GET /api/health` | Liveness and index status |
| `/api/auth/*` | Google login/callback, logout, config, dev login |
| `GET /api/me` | The signed-in user, role and scope |
| `GET /api/notes/{path}` | Rendered body, front matter, relations, observations, Bases views, outgoing links, `can_edit` |
| `GET /api/notes/{path}/backlinks` | Notes linking here, with a context snippet |
| `GET /api/notes/{path}/raw` | The file text, its hash, front matter and body (for the editor) |
| `PUT /api/notes/{path}` | Save front matter and/or body (or whole text) with `base_hash`; 409 on conflict |
| `POST /api/notes` | Create a note from a template: `folder`, `title`, `type`, `maps`, extra `front_matter`, `body` |
| `POST /api/notes/{path}/append` | Append text to the note or to one of its sections |
| `GET /api/editor/config` | Is editing on, what the caller may create (folders, maps), templates, types |
| `GET /api/search?q=` | FTS5 search, ranked, title/alias boosted |
| `GET /api/facets` | Counts by type, map, tag, status, year |
| `GET /api/explore` | Filtered listing and co-mentions |
| `GET /api/maps`, `GET /api/maps/{name}` | Maps and the notes in them |
| `GET /api/diary/calendar?year=`, `/api/diary/{date}`, `/api/diary/on-this-day?date=` | Diary |
| `GET /api/recent` | Recently changed notes |
| `GET /api/graph`, `GET/PUT /api/graph/layout` | Graph nodes/edges and saved 3D layout |
| `/api/users/*`, `/api/api-keys`, `/api/access-requests` | Owner administration; `POST /api/access-requests/{id}/approve` (`kind`, `value`) and `/dismiss` |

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
- **Users** (owner): allowlist, roles, grants, access requests (approve / dismiss), API keys,
  ambient scope, index rebuild.
- **Drift** (`/drift`) and **Ambient** (`/ambient`): the 3D graph, below.
- **Editor** (`/edit/<path>`, owner and editors): the Edit button on a note or diary day opens a
  full-screen CodeMirror 6 editor with Obsidian-like live preview (headings, bold/italic, list
  bullets, checkboxes you can tick, callouts, tables, wikilinks; the markup shows on the line
  you are on), `[[` autocomplete from search with aliases (`[[Title|alias]]`), a properties panel
  for the front matter (type, status, maps as chips, tags, aliases, other fields as key/value),
  Save (⌘S) with the merge view when the file changed underneath (keep mine, use theirs, or
  merge by hand), Cancel with an unsaved-changes guard, and **New note** (`/new`: folder, title,
  type, maps; created from the matching template, then opened in the editor). On a phone the
  editor is full screen with the formatting bar pinned above the keyboard. CodeMirror loads
  lazily with the editor chunk only; the reader entry stays under the bundle limit.

## Drift: the 3D graph

`/drift` (signed in, scoped like every other page) shows the notes as glowing nodes floating in
deep space: 3d-force-graph (three.js) with bloom, exponential fog, a starfield and nebulae.
Nodes are coloured by type (`frontend/src/lib/noteTypes.js`), sized by note length or by number
of links (log-scaled, toggle in the bottom bar), labelled near the camera and for the hubs.
Edges are faint and coloured by kind (blue mentions, teal relations, yellow categories) with
particles flowing in the link direction; category edges are short and strong, so maps act as
gravity wells for their members.

- Search box: type a title and the camera glides to the note. Click a node for its card
  (summary, maps, links, open the note, fly there); hovering lights up its neighbourhood.
- Filters: scope (`default` = knowledge + maps, `knowledge`, `all`), include diary days (off
  by default; diary nodes are small and grey), types, map, status. Filtering never moves nodes.
- Flight modes: the **Flight** picker in the toolbar (top right on desktop, bottom bar on a
  phone) flies the camera and shows preview cards for notes near it. Any press, touch or
  scroll hands control back, and the mode resumes from where the camera is after 8 seconds
  idle (not while a note card, the filters or the search box are open). The choice is kept in
  `localStorage`; `d` switches between Still and the last moving mode. The modes
  (`frontend/src/lib/drift/flight.js`):

  | Mode | id | What it does |
  | --- | --- | --- |
  | Fly-through | `flythrough` | Flies straight through the cloud and out the far side, eases to a stop, turns to a new heading, and goes again. |
  | Wander | `wander` | Drifts aimlessly in and around the cloud, gently looking about. The default. |
  | Orbit | `orbit` | Circles the whole cloud slowly while the height and distance breathe. |
  | Hub hop | `hubhop` | Glides from one well-linked note to another and pauses by each one. |
  | Spiral | `spiral` | Spirals slowly in toward the core, then back out, and repeats. |
  | Comet | `comet` | Swings far out on a long ellipse, then sweeps quickly through the middle. |
  | Link walk | `linkwalk` | Follows links from note to note, wandering wherever they lead. |
  | Still | `still` | No motion. Also the default for reduced-motion devices. |

  Every mode eases into and out of its turns, and switching modes crossfades onto the new
  path. 3D lite runs the same modes (the camera maths costs nothing next to rendering); the 2D
  view plays each mode as a pan to where the camera looks and a zoom from how close it is.
- Layout: the force layout runs once; the owner's **Save this layout** stores the positions
  (`PUT /api/graph/layout`) so every visit looks the same. New notes since the save are placed
  next to their neighbours and settled; **Re-layout** starts the simulation over.
- Quality: `3D` (bloom, up to 64 labels, DPR ≤ 1.5), `3D lite` (no bloom, DPR 1, fewer labels),
  `2D` (force-graph on a canvas). Phones and devices without WebGL start in `2D`; low-memory,
  save-data and reduced-motion devices start in `3D lite`. Rendering pauses in hidden tabs.
- Everything three.js is a lazy chunk; `pnpm build:check` fails the build if the reader
  entry ever preloads it.

### Ambient display (`/ambient`)

A kiosk screensaver for the ambient display: full screen, no chrome, no cursor, one flight
mode forever, data refreshed every 30 minutes, and it keeps the last good graph through network
errors (retrying with backoff). Authentication is an API key with the `ambient` scope in the
URL **fragment**, which never reaches the server or its logs:

```
https://knowledge.markcheli.com/ambient#key=kn_...                       # previews on
https://knowledge.markcheli.com/ambient#key=kn_...&privacy=1             # titles only, no preview text
https://knowledge.markcheli.com/ambient#key=kn_...&privacy=1&mode=orbit  # pick the flight mode
```

**Choosing the ambient flight mode.** The page flies one mode (ids in the Drift table above):

1. `#mode=<id>` in the URL fragment, if present (changing the fragment later switches live);
2. otherwise the server default, `KNOWLEDGE_AMBIENT_MODE=<id>` in the deployment's env
   (served to the page in `GET /api/me` as `ambient_mode`; restart the container to apply);
3. otherwise `wander`.

To switch the ambient display later, change `KNOWLEDGE_AMBIENT_MODE` (affects every kiosk
that has no `#mode=`), or add `&mode=<id>` to that kiosk's URL.

The page reads the key once, keeps it in `sessionStorage`, strips it from the address bar and
sends it as `X-API-Key`. It calls `GET /api/me`, `GET /api/graph`, `GET /api/graph/layout` and
`GET /api/health` only (`backend/tests/api/test_ambient_display.py` pins that list). Privacy
mode can also be switched live from the embedding page:

```js
iframe.contentWindow.postMessage({ type: 'privacy', value: true }, 'https://knowledge.markcheli.com')
```

A page that keeps the frame loaded but out of sight can stop its drawing the same way, with
`{ type: 'visible', value: false }`, and start it again with `true` (it saves a small computer the work).

To embed the page in a frame, set `KNOWLEDGE_AMBIENT_FRAME_ANCESTORS` to the embedding origin
(for example `http://127.0.0.1:8765`); every other page stays unframeable.

### Performance checks

`python3 scripts/make_perf_vault.py` writes a synthetic vault (700 knowledge notes, 20 maps,
3,000 edges, 2,300 diary days; nothing real) to `tests/fixtures/perf-vault/`, gitignored. Point
`KNOWLEDGE_VAULT_PATH` at it, then `frontend/scripts/perf-probe.mjs` drives a Chrome started
with `--remote-debugging-port` to report frame times, draw calls and a screenshot (the header
of the script has the commands).

The index rebuilds fully on start (about 3 s for 3,000 notes) and again, debounced, whenever
the vault changes; renames and bulk syncs therefore need no special handling.

## Layout

```
backend/        FastAPI app (app/), tests (tests/)
frontend/       Vue app
tests/fixtures/vault   Synthetic vault used by tests and the CI smoke test
docker/         entrypoint
docs/           The 3D graph API contract (api-graph.md) and screenshots
```

## Related

- [Live demo](https://knowledge-demo.markcheli.com): the same image with a made-up vault.
- [mcp-oauth](https://github.com/MCheli/mcp-oauth): the OAuth 2.1 server vendored for the
  `/mcp` connector's sign-in.
- [server.markcheli.com](https://server.markcheli.com)
  ([source](https://github.com/MCheli/server-site)): the k3s server it runs on, and how that is
  built and backed up.

Built by [Mark Cheli](https://markcheli.com).
