# Graph API contract

For the session building the 3D view at `/drift` (and the ambient slide at `/ambient`). Both
endpoints are scoped: a caller only ever receives nodes and edges they may see, so the view
needs no filtering of its own.

## Authentication

- Browser: the session cookie set by Google sign-in or the dev login (`withCredentials`).
- Ambient display: an API key with the `ambient` scope, sent as `X-API-Key: kn_…`. Such a key
  may call `GET /api/graph`, `GET /api/graph/layout`, `GET /api/notes/{path}` (summary fields
  only), `GET /api/recent`, `GET /api/maps` and `GET /api/me`. It sees the owner-configured
  ambient scope (default: `knowledge/` and `maps/`, minus notes in the Health, Money and
  Documents maps). Everything else answers 403.

## GET /api/graph

Query parameters:

| Name | Values | Default | Meaning |
| --- | --- | --- | --- |
| `scope` | `default` \| `knowledge` \| `all` | `default` | `default` = `knowledge/` + `maps/`; `knowledge` = `knowledge/` only; `all` = every folder except `templates/` |
| `include_diary` | `true` \| `false` | `false` | add diary day notes (`03-diary/YYYY/MM/YYYY-MM-DD.md`) and their edges |

Underscore files (`_state.md`, `_month-summary.md`, …) are never nodes.

Response:

```json
{
  "scope": "default",
  "include_diary": false,
  "nodes": [
    {
      "id": "knowledge/Kei Truck.md",
      "title": "Kei Truck",
      "type": "thing",
      "maps": ["Vehicles"],
      "status": "active",
      "size_words": 92,
      "degree": 5,
      "summary_short": "A tiny Japanese pickup bought in spring 2026 to haul mulch…",
      "updated": "2026-11-20"
    }
  ],
  "edges": [
    { "source": "knowledge/Kei Truck.md", "target": "knowledge/Old Hatchback.md", "kind": "relation:supersedes", "weight": 1 },
    { "source": "knowledge/Kei Truck.md", "target": "maps/Vehicles.md", "kind": "category", "weight": 1 },
    { "source": "knowledge/Garden Project.md", "target": "knowledge/Kei Truck.md", "kind": "inline", "weight": 2 }
  ]
}
```

- `id` is the vault-relative path and is stable across rebuilds unless the file moves.
- `maps` carries the map notes' titles (`"People Hub"`), whichever name the note's `categories`
  used (`[[People]]`, `[[People Hub]]`, an alias), each map once; filter nodes by comparing with
  a map node's `title`.
- `type` is the front-matter type (`person`, `place`, `organisation`, `project`, `thing`,
  `technology`, `topic`, `event`, `map`) or folder-derived: `diary` (diary days), `summary`
  (other diary files), `about` (`01-about-me/`), `system` (`02-systems/`), `note` (no type).
  Colours per type live in `frontend/src/lib/noteTypes.js`; reuse that module.
- `degree` counts distinct edges (either direction) within this response.
- `edges[].kind` is `inline` (a `[[wikilink]]` in the body), `relation:<type>` (a line under
  `## Relations`, e.g. `relation:part_of`, `relation:lives_in`) or `category` (the note's
  front-matter `categories`, pointing at the map note). `weight` is how many times that
  (source, target, kind) occurs. Edges are directed source → target and deduplicated per kind;
  a pair may appear with several kinds.
- Self-links are dropped. Edges to notes outside the caller's scope are dropped.

Size: the real vault gives roughly 700 nodes and 6,000 edges for `default`, ~3,000 nodes and
~50,000 edges for `all` with `include_diary=true`.

## GET /api/graph/layout?scope=default

Returns the owner-saved 3D positions, keyed by node id, filtered to the nodes the caller may
see:

```json
{
  "scope": "default",
  "positions": { "knowledge/Kei Truck.md": [12.5, -3.0, 40.1] },
  "updated_at": "2026-11-23T22:10:00+00:00",
  "node_count": 701
}
```

With no saved layout: `positions` is `{}` and `updated_at` is `null`. Nodes missing from
`positions` (new notes since the layout was saved) need a position from the client.

## PUT /api/graph/layout?scope=default

Owner only (session cookie). Body:

```json
{ "positions": { "knowledge/Kei Truck.md": [12.5, -3.0, 40.1] } }
```

Each value must be `[x, y, z]`. Replaces the stored layout for that scope. Response:
`{ "scope", "node_count", "updated_at" }`.

## Related endpoints

- `GET /api/notes/{path}` — full note (ambient keys: summary fields only). Use it for the
  hover/selection panel.
- `GET /api/notes/{path}/backlinks` — who links here, with the sentence of context.
- `GET /api/health` — `index.notes`, `index.links`, `index.build_seconds`, `index.updated_at`;
  poll it to notice a rebuild and refetch the graph.
