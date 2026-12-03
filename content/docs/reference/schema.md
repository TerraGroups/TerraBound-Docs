---
title: "Schema 1, HTTP/C ABI & Operations"
description: "Authoritative Schema 1 GeoJSON specification, FlatGeobuf encoding, HTTP endpoints, C ABI contract, error codes, and operations."
weight: 10
---

This document specifies TerraBound 1.1.0's data format (Schema 1), spatial resolution and business decision contracts, complete HTTP API input/output schemas, C ABI (ABI 1), and production operations guidelines.

---

## 1. Administrative Entities & Data Format

Each administrative division corresponds to a `Feature` inside a GeoJSON `FeatureCollection` with 2D `Polygon` or `MultiPolygon` geometry (`[longitude, latitude]` coordinate order, WGS-84 / `EPSG:4326`).

### 1.1 `properties` Field Specification

| Field | Type | Rule |
| --- | --- | --- |
| `schema_version` | `integer` | Must be `1` |
| `stable_id` | `string` | Globally unique entity identifier, non-empty, max 512 UTF-8 bytes |
| `source_id` | `string` | Upstream source identifier, non-empty, max 512 UTF-8 bytes |
| `adm0` | `AdminUnit` | Required; `code` must be 2-letter uppercase ISO 3166-1 alpha-2 |
| `adm1` / `adm2` / `adm3` / `adm4` / `adm5` | `AdminUnit \| null` | Standardized 6-tier schema (`adm1`=Province/State, `adm2`=Prefecture/Macrocounty, `adm3`=District/County, `adm4`=Township/Subdistrict, `adm5`=Village/Community; standard WOF builds populate `adm0`–`adm3`, while regional `adm4`–`adm5` shards attach via [Runtime Extensions](../../engine/extensions-adm4-adm5/) or `layers.township`) |
| `code` / `level` | `string / u8` | Optional derived fields; if present, must match the deepest populated unit (`0..=5`) |

`AdminUnit` structure:
- `stable_id`: Unique unit identity, also used as the lookup key in external i18n language packs.
- `code_scheme`: Code scheme identifier (e.g., `iso3166-1`, `gb2260`, `gb10114`, `wof`, `synthetic`).
- `code`: Non-empty ASCII administrative code, max 256 bytes.
- `name`: `{"zh": "...", "en": "...", "local": "..."}` (`zh` and `en` required, `local` optional).
- `local_type`: Optional native administrative designation (e.g., `"Province"`, `"Prefecture-level city"`, `"County"`, `"Département"`, `"Township"`).

Reference sample: [`data/sample/sample.geojson`](https://github.com/TerraGroups/TerraBound/blob/main/data/sample/sample.geojson).

### 1.2 FlatGeobuf (`.fgb`) Full-Precision Compilation vs Optional Simplification

`terrabound-FGBbuilder` compiles validated Schema 1 inputs into FlatGeobuf files with a Packed Hilbert R-Tree spatial index:
- CRS is declared as `EPSG:4326` (2D XY only), header `metadata` contains `{"schema_version": 1, "identity_schema": 1}`, and canonical properties are stored in a single `properties` string column.
- **Default Full-Precision Compilation (`--simplify 0.0`, no `--max-level`)**: Preserves every original `f64` vertex and interior hole losslessly without simplification or quantization. Output is written to a staging file, reloaded, and verified entity-by-entity before atomic replacement. Used for the **primary point-resolution dataset** and **full-precision boundary exports**.
- **Optional Topology-Preserving Simplification & LOD Generation (`--simplify <deg>` / `--max-level <0..4>` / `--lod-dir <DIR>`)**: Detects shared boundary arcs and degree-≥3 junctions across adjacent polygons, applying consistent Visvalingam-Whyatt simplification (reverting individual rings if simplification would cause self-intersection or collapse) and dissolving lower levels into parent outlines when `--max-level` is set. `--lod-dir` stages and verifies all requested tiers in a temporary directory before committing them; any tier failure exits with a non-zero status without polluting existing files.

---

## 2. Spatial Resolution, Match States & Round-Trip Lookup

### 2.1 Resolution Priority & Business Decision Rules

1. **`exact`**: The coordinate lies inside a polygon or within boundary tolerance (`1e-7°`, excluding holes). Phase 1 checks all spatially intersecting extension shards and the primary engine first: deepest administrative level wins (`adm5 > adm4 > adm3 > adm2 > adm1 > adm0`); same-level overlaps resolve by **Last-Wins** (later attached extension wins), then lexicographical `stable_id`.
2. **`nearest_snap`**: Runs in Phase 2 **only when no layer matches `exact`**. When `allow_snap = true` (enabled by default), searches all layers for the closest polygon edge (including hole edges) within geodesic `snap_threshold_meters` (default `50,000` m, max `100,000` m) and populates `snap_distance_meters`. **Guidance**: Keep snapping enabled (with an application-appropriate `snap_distance_meters` cutoff) for coastal/island GPS drift; **set `allow_snap = false` whenever strict point-in-polygon containment is required**.
3. **`disputed_area`**: When strict exact mode (`allow_snap = false`) is requested and the point falls outside all polygons inside a narrow unclaimed cross-border micro-seam (`<= 2,000` m from polygons of at least two distinct `adm0.code` countries, e.g., after disputed-border clipping/sliver pruning):
   - `match_type = "disputed_area"`, `stable_id = null`, `resolved_level = null`, `hierarchy_codes = []`, `adm0.code = "ZZ"` (`"Disputed Area"` / `"争议地区"`)
   - `formatted_address = "<Nearest Reference>附近，争议地区"` (for `zh*`, preferring the authoritative custom overlay side—e.g., `"中国西藏自治区山南市错那市附近，争议地区"`) or `"Near <Nearest Reference>, Disputed Area"`, with `snap_distance_meters` recording distance to the reference boundary.
4. **`no_match`**: Returned when no polygon matches and the point is not inside a cross-border seam (or exceeds `snap_threshold_meters`):
   - `match_type = "no_match"`, `stable_id = null`, `resolved_level = null`, `hierarchy_codes = []`
   - `adm0.code = "ZZ"` (ISO reserved placeholder code with `"Unknown Region"` / `"未知区域"`)
   - **Caller Warning**: Always branch on `match_type` and `resolved_level`—**never persist `"ZZ"` as a real ISO country**. Without a separate ocean or coverage mask, `no_match` means "outside loaded polygons (beyond snap threshold)" and cannot alone distinguish international waters from an unloaded country/data gap (inspect `GET /api/v1/info` `bounds` and `provenance.json` for dataset coverage).

### 2.2 Point-to-Boundary Round-Trip & Homonym Rules

`BoundaryQuery` supports the following filters (at least one non-blank criterion required; `NULL`/`None`/`{}` in C ABI / Python SDK or an unfiltered HTTP `GET /api/v1/boundary` exports all features in the selected tier):
- **Exact Entity Round-Trip (Recommended)**: Pass `ResolveResult.stable_id` directly as `{"stable_id": "<id>"}` (or `?stable_id=<id>`) for an unambiguous $O(1)$ lookup.
- **Code Lookup**: Combine `adm0`, `code_scheme`, and `code` (e.g., `{"adm0": "FR", "code_scheme": "synthetic", "code": "test-1"}`). Omitting `adm0` when two countries share the same numeric code returns all matching countries' entities.
- **Name Search & Disambiguation**: `name` supports full Chinese/English/local names, case-insensitive matching, and common short names (e.g., stripping `District`/`County`/`区`/`县`/`街道`/`社区居委会`). Homonyms return **all matching entities** sorted deterministically by `stable_id`; disambiguate with `adm0`, `adm1`, `adm2`, `adm3`, `adm4`, `adm5`.
- **Viewport & Depth Filters**: `bbox` (`[min_lon, min_lat, max_lon, max_lat]`) performs **R-Tree bounding-box intersection filtering**—returning complete, unclipped features whose bounding box intersects `bbox` (**no geometric clipping**) while automatically suppressing parent `ADM3`/`ADM4` polygons covered by deeper attached extensions. `max_level` (`0..=5`) filters by maximum administrative depth.

### 2.3 Multi-Language Fallback Semantics

Requested `lang` is normalized to lowercase hyphenated form (e.g., `zh_HK` → `zh-hk`), matching the exact locale first, then its base language tag. If unmapped or no pack is loaded, Chinese requests fall back through built-in `zh → en → local` and all other languages fall back through `en → local`. `display_names.<level>.language` always records the actual language served.

---

## 3. HTTP API

`terrabound-server` listens on `127.0.0.1:8080` by default:

| Method & Path | Description |
| --- | --- |
| `GET /health` | Liveness check returning status, mode, `primary_source`, feature count, and uptime |
| `GET /api/v1/info` | Engine mode, `primary_source`, spatial `bounds`, loaded languages, loaded LODs, and `mmap_stats` |
| `POST /api/v1/resolve` | Single-coordinate resolution (always uses the primary engine) |
| `POST /api/v1/batch_resolve` | Batch resolution (1–1,000 points; per-point input errors are reported inline by `index`) |
| `POST /api/v1/convert` | Convert `(longitude, latitude)` between `wgs84`, `cgcs2000`, `gcj02`, and `bd09` |
| `GET /api/v1/boundary` | Streaming GeoJSON `FeatureCollection` (or `?format=compact`) filtered by `stable_id`, `code`, `name`, `adm0..adm5`, `bbox`, `zoom`, `lod`, `max_level` |

### 3.1 Primary Engine vs Progressive LOD Tiers (`L0`–`L3`)

| Tier | File | `zoom` Range | Aggregation & Default Tolerance | Role |
| --- | --- | --- | --- | --- |
| `L0` | `boundaries_l0.fgb` | `zoom < 4` | Country outlines (`max_level=0`, `0.05°`) | Global/continental map overview |
| `L1` | `boundaries_l1.fgb` | `4 <= zoom < 8` | ADM1 state/province outlines (`max_level=1`, `0.01°`) | National/provincial map rendering |
| `L2` | `boundaries_l2.fgb` | `8 <= zoom < 12` | Simplified full dataset (`max_level=None`, `0.001°`; `adm0`–`adm3` in standard WOF/extension builds) | City/district mid-zoom rendering |
| `L3` | `boundaries.fgb` | `zoom >= 12` | Full-precision dataset (`max_level=None`, `0.0°`; `adm0`–`adm3` in standard WOF/extension builds) | **Primary point-resolution dataset** + high-zoom exact boundaries |

- **Full-Precision Primary Guarantee**: `/api/v1/resolve` and `/api/v1/batch_resolve` always execute against `primary`. When `--lod-dir <DIR>` is used without an explicit `--data` or `--release`, **`boundaries.fgb` must exist in `<DIR>`** or startup fails. To intentionally run degraded point resolution against `L2`/`L1`/`L0` in constrained setups, pass `--allow-degraded-lod`; `GET /api/v1/info` exposes `primary_source` (`"l3"`, `"explicit"`, or degraded `"l2"`/`"l1"`/`"l0"`).
- **Shared Single File & Memory Instance (`boundaries.fgb`)**: `boundaries.fgb` is an unsimplified (`0.0°`) full-hierarchy `.fgb` identical to a standalone `--output <file.fgb>` build. You do **not** need a separate master `.fgb` copy on disk: `MultiLodEngine` shares a single `Arc<TerraBoundEngine>` (and single `mmap` / LRU cache) between `primary` and `levels[L3]`, and CLI, C/Python SDKs, and release scripts can point directly to `boundaries.fgb`.
- **Dictionary Loading**: `--lod-dir` works alongside `--i18n <DIR>`, verifying `manifest.json` SHA-256 digests at startup and loading dictionaries onto the primary engine (failing startup immediately if invalid).

### 3.2 Endpoint Input Parameters & Response Schemas

All JSON endpoints share the envelope `{"code": <i32>, "message": "<string>", "data": <object?>}` (`code = 0, message = "success"` on success).

#### 1) `GET /health` — Liveness Check

- **Input**: None
- **Output (`data`)**:

| Field | Type | Description |
| --- | --- | --- |
| `status` | `string` | Always `"ok"` |
| `mode` | `string` | Engine mode: `"in_memory"` or `"mmap"` |
| `primary_source` | `string` | Primary source: `"explicit"`, `"l3"`, or degraded `"l2"` / `"l1"` / `"l0"` |
| `feature_count` | `integer` | Total polygons loaded in the primary engine |
| `uptime_seconds` | `integer` | Process uptime in seconds |
| `version` | `string` | Server package version (e.g., `"1.0.0"`) |

```json
{"code":0,"message":"success","data":{"status":"ok","mode":"mmap","primary_source":"l3","feature_count":47172,"uptime_seconds":128,"version":"1.0.0"}}
```

#### 2) `GET /api/v1/info` — Dataset & Cache Diagnostics

- **Input**: None
- **Output (`data`)**:

| Field | Type | Description |
| --- | --- | --- |
| `version` | `string` | Server version |
| `mode` | `string` | `"in_memory"` or `"mmap"` |
| `crs` | `string \| null` | Primary dataset CRS string (e.g., `"EPSG:4326"` or `"EPSG:4490"`) |
| `coord_type` | `string` | Primary dataset canonical coordinate type (e.g., `"wgs84"`, `"cgcs2000"`) |
| `primary_source` | `string` | Primary dataset source tag |
| `feature_count` | `integer` | Polygon count in the primary engine (excludes extension shard features) |
| `bounds` | `number[4] \| null` | Combined bounding box `[min_lon, min_lat, max_lon, max_lat]` across primary dataset and attached extensions |
| `loaded_languages` | `string[]` | Loaded i18n locale codes (e.g., `["en","ja","zh"]`) |
| `loaded_lods` | `string[]` | Loaded LOD tiers (e.g., `["l0","l1","l2","l3"]`) |
| `extensions` | `ExtensionLayerInfo[]` | Attached ADM4–ADM5 extension shards (`id`, `path`, `features`, `min_level`, `max_level`, `adm0`, `adm1`, `bounds`, `has_sidecar_index`) |
| `mmap_stats` | `object \| null` | `null` in `in_memory` mode; in `mmap` mode: `{"features", "geometry_decodes", "cache_entries", "cache_weight_bytes", "cache_budget_bytes"}` |
| `uptime_seconds` | `integer` | Process uptime in seconds |

#### 3) `POST /api/v1/resolve` — Single-Coordinate Reverse Geocoding

- **Headers**: `Content-Type: application/json` (max body size `256 KiB`)
- **Input Parameters (JSON Body)**:

| Field | Type | Required / Default | Description |
| --- | --- | --- | --- |
| `longitude` | `number` | **Required** | Finite longitude `[-180.0, 180.0]` |
| `latitude` | `number` | **Required** | Finite latitude `[-90.0, 90.0]` |
| `coord_type` | `string` | Optional, default `"wgs84"` | Input CRS: `"wgs84"`, `"cgcs2000"`, `"gcj02"`, or `"bd09"` |
| `allow_snap` | `bool` | Optional, default `true` | Enable coastline/island snapping; set `false` for strict containment |
| `snap_threshold_meters` | `number` | Optional, default `50000.0` | Maximum snap radius in meters, range `(0, 100000]` |
| `lang` | `string \| null` | Optional, default `null` | Target language code (e.g., `"zh"`, `"zh-hk"`, `"en"`, `"ja"`, `"fr"`) |

- **Output (`data`: `ResolveResult`)**:

| Field | Type | Description |
| --- | --- | --- |
| `stable_id` | `string \| null` | Deepest matched entity identity (`null` on `disputed_area` / `no_match`) |
| `match_type` | `string` | `"exact"` \| `"nearest_snap"` \| `"disputed_area"` \| `"no_match"` |
| `resolved_level` | `integer \| null` | Matched depth `0` (`adm0`) .. `5` (`adm5`), or `null` when unmatched |
| `formatted_address` | `string` | Full hierarchy address localized for requested `lang` |
| `formatted_address_en` | `string` | Standardized English hierarchy string |
| `adm0` | `AdminUnit` | Country/territory unit (always present; `adm0.code == "ZZ"` when unmatched) |
| `adm1` .. `adm5` | `AdminUnit` | Level 1–5 units (omitted when absent) |
| `hierarchy_codes` | `string[]` | Ordered `code` list from `adm0` to deepest matched level (`[]` when unmatched) |
| `display_names` | `object` | Localized names map: `{"adm0": {"name": "...", "language": "..."}, ...}` |
| `snap_distance_meters` | `number` | Geodesic snap/reference distance in meters (only on `nearest_snap` / `disputed_area`) |
| `latency_us` | `integer` | Execution latency in microseconds |

```bash
curl -s -X POST http://127.0.0.1:8080/api/v1/resolve \
  -H "Content-Type: application/json" \
  -d '{"longitude":0.5,"latitude":0.5,"allow_snap":false,"lang":"en"}'
```

Complete JSON response example:

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "stable_id": "sample_district",
    "display_names": {
      "adm0": { "name": "Synthetic", "language": "en" },
      "adm1": { "name": "Sample Province", "language": "en" },
      "adm3": { "name": "Sample District", "language": "en" }
    },
    "match_type": "exact",
    "resolved_level": 3,
    "formatted_address": "Sample District, Sample Province, Synthetic",
    "formatted_address_en": "Sample District, Sample Province, Synthetic",
    "adm0": {
      "stable_id": "sample_country",
      "code_scheme": "synthetic",
      "code": "XX",
      "name": { "zh": "合成国家", "en": "Synthetic", "local": "Synthetic" }
    },
    "adm1": {
      "stable_id": "sample_province",
      "code_scheme": "synthetic",
      "code": "XX-01",
      "name": { "zh": "样本省", "en": "Sample Province", "local": "Sample Province" }
    },
    "adm3": {
      "stable_id": "sample_district",
      "code_scheme": "synthetic",
      "code": "XX-01-01",
      "name": { "zh": "样本区", "en": "Sample District", "local": "Sample District" }
    },
    "hierarchy_codes": ["XX", "XX-01", "XX-01-01"],
    "latency_us": 18
  }
}
```

#### 4) `POST /api/v1/batch_resolve` — Batch Coordinate Resolution

- **Input Parameters (JSON Body)**: `{"points": [ResolveRequest, ...]}` with `1 <= points.length <= 1000` (response budget `4 MiB`).
- **Output (`data`: `BatchItem[]`)**:

| Field | Type | Description |
| --- | --- | --- |
| `index` | `integer` | Zero-based index into request `points` array |
| `result` | `ResolveResult` | Present when item succeeds |
| `error` | `{"code": i32, "message": string}` | Present when item fails validation (batch returns HTTP `200`) |

```bash
curl -s -X POST http://127.0.0.1:8080/api/v1/batch_resolve \
  -H "Content-Type: application/json" \
  -d '{"points":[{"longitude":0.5,"latitude":0.5,"allow_snap":false},{"longitude":200.0,"latitude":0.0}]}'
# => {"code":0,"message":"success","data":[{"index":0,"result":{...}},{"index":1,"error":{"code":1001,"message":"..."}}]}
```

#### 5) `GET /api/v1/boundary` — Boundary Lookup & Streaming Export

- **Input Parameters (Query String; 17 supported keys, unknown keys fail with `1001`)**:

| Parameter | Type | Description |
| --- | --- | --- |
| `stable_id` | `string` | Exact entity identifier ($O(1)$ match) |
| `adm0` | `string` | Country/territory `adm0.code` (e.g., `CN`, `FR`, `US`) |
| `code_scheme` | `string` | Code scheme identifier (e.g., `gb2260`, `wof`, `synthetic`) |
| `code` | `string` | Administrative code |
| `name` | `string` | Full or suffix-trimmed name (`zh`/`en`/`local`, case-insensitive) |
| `adm1` / `adm2` / `adm3` / `adm4` / `adm5` | `string` | Hierarchy name/code disambiguation filters |
| `bbox` | `string` | Comma-separated `min_lon,min_lat,max_lon,max_lat` (`min_lon <= max_lon`) |
| `coord_type` | `string` | Input CRS of `bbox` filter: `"wgs84"` (default), `"gcj02"`, or `"bd09"` |
| `output_coord_type` | `string` | Output geometry CRS: `"wgs84"` (default), `"cgcs2000"`, `"gcj02"`, or `"bd09"` |
| `zoom` | `number` | Map zoom routing (`<4`→`L0`, `4..8`→`L1`, `8..12`→`L2`, `>=12`→`L3` + extensions; `12..15` auto-caps `max_level=4` when ADM5 extensions are loaded, `>=15` unlocks `ADM5`) |
| `lod` | `integer` | Explicit LOD tier `0..=3` (overrides `zoom`) |
| `max_level` | `integer` | Maximum administrative depth filter `0..=5` |
| `format` | `string` | `"geojson"` (default) or `"compact"` |

- **Response Headers**: `Content-Type` (`application/geo+json` or `application/json`), `Content-Disposition`, `X-TerraBound-Feature-Count: <N>`.
- **Output Body**:
  - `format=geojson` (default): Streaming RFC 7946 `FeatureCollection`: `{"type": "FeatureCollection", "numberReturned": <N>, "features": [...]}`; each `Feature` contains `id` (`stable_id`), `bbox` (`[f64; 4]`), `geometry`, and feature `properties` (`schema_version`, `id`, `stable_id`, `source_id`, `code`, `name`, `name_en`, `level`, `formatted_address`, `formatted_address_en`, `adm0`, `adm1`, `adm2`, `adm3`, `adm4`, optional `adm5`, `centroid`).
  - `format=compact`: `{"code": 0, "message": "success", "data": {"count": <N>, "items": [{"stable_id", "code", "code_scheme", "level", "name": {"zh", "en", "local"?}, "bbox": [f64; 4]}, ...]}}` (zero geometry decoding).

```bash
# Exact boundary round-trip
curl -s -D - "http://127.0.0.1:8080/api/v1/boundary?stable_id=sample_district"

# Viewport bbox intersection + compact metadata response
curl -s "http://127.0.0.1:8080/api/v1/boundary?bbox=-0.5,-0.5,1.5,1.5&zoom=10&format=compact"
# => {"code":0,"message":"success","data":{"count":1,"items":[{"stable_id":"sample_district","code":"XX-01-01","code_scheme":"synthetic","level":3,"name":{"zh":"样本区","en":"Sample District","local":"Sample District"},"bbox":[0.0,0.0,1.0,1.0]}]}}
```

#### 6) `POST /api/v1/convert` — Coordinate System Conversion

- **Headers**: `Content-Type: application/json` (max body size `256 KiB`)
- **Input Parameters (JSON Body)**:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `longitude` | `number` | **Required** | Finite longitude `[-180.0, 180.0]` |
| `latitude` | `number` | **Required** | Finite latitude `[-90.0, 90.0]` |
| `from` | `string` | **Required** | Source CRS: `"wgs84"`, `"cgcs2000"`, `"gcj02"`, or `"bd09"` |
| `to` | `string` | **Required** | Target CRS: `"wgs84"`, `"cgcs2000"`, `"gcj02"`, or `"bd09"` |

- **Output (`data`)**: `{"longitude": <f64>, "latitude": <f64>, "coord_type": "<to>", "epsg": <4326 | 4490 | null>}` (`epsg` is `4326` for `wgs84`, `4490` for `cgcs2000`, and `null` for `gcj02`/`bd09`).

### 3.3 Response Envelope, Streaming Consumption & Error Codes

JSON endpoints return `{"code": <i32>, "message": "<string>", "data": <object?>}`. `GET /api/v1/boundary` streams a standard `application/geo+json` `FeatureCollection` by default; compare the **`X-TerraBound-Feature-Count` response header** and body `numberReturned` against parsed `features.length`.

- **Query Cost & Large Result Consumption**:
  - Relative cost (lowest to highest): `stable_id` / `code` lookup (single feature decode) < `bbox` + `zoom` (viewport candidates on simplified tier) < empty filter (whole-dataset stream). Use `?format=compact` to inspect candidate metadata and `bbox` values with zero geometry decoding.
  - **Mid-Stream Interruptions**: If an I/O error or disconnect occurs during streaming, the chunked body terminates early without closing `]}`; clients must verify full JSON parse completion and `features.length === numberReturned`.
  - **Antimeridian-Crossing Viewports (`±180°`)**: `bbox` requires `min_lon <= max_lon`. When a map viewport crosses `±180°` (`west_lon > east_lon`), issue two queries (`bbox=west_lon,min_lat,180,max_lat` and `bbox=-180,min_lat,east_lon,max_lat`) and deduplicate features by `feature.id` (`stable_id`).

| Code | Meaning | HTTP Status |
| --- | --- | --- |
| `0` | Success | `200` |
| `1001` | Invalid parameter, query filter, or JSON payload | `400` / `415` / `422` |
| `1002` | Request body exceeds 256 KiB limit | `413` |
| `1003` | Admission, compute, response buffer, or stream slot exhausted (zero-queue fast fail; retry with backoff) | `503` |
| `1004` | Single/batch JSON response exceeds 4 MiB budget | `413` |
| `1500` | Internal processing failure | `500` |

---

## 4. C ABI (`terrabound.h`)

Header: [`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h)

1. **ABI Handshake**: Check `tb_abi_version() == TB_ABI_VERSION` (`1`) before opening handles.
2. **Engine Handles & Runtime Extensions**:
   - `tb_engine_open_in_memory(path)`: Eager in-memory loader for GeoJSON / `.fgb`.
   - `tb_engine_open_mmap(path)`: On-demand memory-mapped loader for validated `.fgb` files.
   - `tb_engine_open_in_memory_release(manifest)` / `tb_engine_open_mmap_release(manifest)`: Verifies `release.json` digests, loads bundled dictionaries, and auto-attaches bundled `extensions`.
   - `tb_engine_attach_extension(engine, path)` / `tb_engine_attach_extension_dir(engine, dir)` / `tb_engine_load_i18n_dir(engine, dir)`: Dynamically attach ADM4–ADM5 shards and merge extra `i18n` directories before running concurrent queries.
3. **Point Resolution (`tb_resolve_json`)**: Length-negotiated caller buffer—probe with `output = NULL, capacity = 0` to obtain `required` (including trailing NUL), allocate `required` bytes, and call again (`0` = success, `1` = buffer too small, negative = invalid pointer/coordinate/options).
4. **Boundary Lookup (`tb_boundary_json`)**: Accepts all `BoundaryQuery` fields (`stable_id`, `adm0`, `code_scheme`, `code`, `name`, `adm1..adm5`, `bbox`, `max_level`, `coord_type`, `output_coord_type`), allocates the complete GeoJSON `FeatureCollection` synchronously, and requires `tb_json_free` once consumed. **Low-Memory Devices**: Avoid `NULL`/`{}` exports on large datasets; narrow queries with `stable_id`, `code`, `bbox`, or `max_level` and cap shared `mmap`/extension cache via `tb_engine_set_cache_budget_bytes`.
5. **Thread Safety & Lifetime**: A single `tb_engine_t*` supports concurrent read-only queries across threads using distinct output buffers/result slots; call `tb_engine_close` after all queries finish.

---

## 5. Release Bundles, Rollouts, Rollbacks & Operations

### 5.1 Immutable Releases (`release.json`) & Data Provenance

`tools/build/release.py pack` bundles binaries, `.fgb` datasets, optional `--extension` `.fgb` shards (+ `.tbidx` sidecars under `data/extensions/`, declared in `"extensions"`), optional `i18n` packs, and `provenance.json` (recording `id`, `version`, `acquired_from`, `sha256`, `crs`, `coverage`, and license files per upstream source) into a new immutable directory with a content-addressed `release_id`. `open_release` verifies target triple, engine/schema versions, and every file's SHA-256 before serving.

### 5.2 Safe Rollout & Rollback Procedure

`MmapEngine` requires underlying `.fgb` files to remain strictly immutable while open (Windows also locks mapped files with `FILE_SHARE_READ`):
1. **Pack & Verify Offline**: Build into a new versioned directory (e.g., `/srv/terrabound/releases/20261125-v2`) and run `python tools/build/release.py verify .../release.json` plus sample queries.
2. **Blue/Green Switch**: Start a new server instance pointing to the new `release.json`, verify `/health` and `/api/v1/info` (`feature_count`, `primary_source`, `loaded_languages`), switch traffic at the reverse proxy or symlink, and send `SIGINT`/`SIGTERM` to drain the old process.
3. **Instant Rollback**: Retain the previous verified release directory; if anomalies appear, repoint traffic or restart against the previous `release.json` directory immediately.

### 5.3 Resource Budgets & Public Exposure Requirements

Default per-process budgets (`crates/terrabound-server/src/main.rs`):
- `16` concurrent HTTP requests (`/health` bypasses admission for liveness probes);
- `2` blocking compute slots (zero queue; excess load immediately returns `503` / `code: 1003`);
- `8 × 4 MiB` JSON response buffers and `256 KiB` request body limit;
- `2` concurrent boundary streams (`2 × 64 KiB` queued chunks per stream).

**Production Checklist**:
- Monitor `/health`, `/api/v1/info` `mmap_stats` (`geometry_decodes`, `cache_entries`, `cache_weight_bytes`), and HTTP `503` rates; scale horizontally across multiple worker processes (which share OS `mmap` page cache) according to CPU core count.
- `terrabound-server` is designed as an internal/sidecar microservice without built-in TLS, authentication, or per-IP rate limiting. When exposing publicly, terminate HTTPS/TLS and enforce authentication, request timeouts, and rate limits at an upstream reverse proxy (Nginx / Envoy / cloud load balancer), after benchmarking peak RSS and throughput with your target dataset.

---

## 6. CLI & Server Startup Parameter Reference

### 6.1 `terrabound-server` Startup Flags

| Flag | Default | Description |
| --- | --- | --- |
| `-d, --data <PATH>` | `data/sample/sample.geojson` | Primary dataset path (`.fgb` or `.geojson`) |
| `--release <MANIFEST>` | None | Open a verified `release.json` bundle (overrides `--data` and loads bundled dictionaries) |
| `--lod-dir <DIR>` | None | Serve progressive `boundaries_l0.fgb`..`boundaries.fgb` tiers; requires `boundaries.fgb` unless `--data`/`--release` or `--allow-degraded-lod` is passed |
| `--allow-degraded-lod` | `false` | Explicitly allow point resolution to fall back to `l2`/`l1`/`l0` when `boundaries.fgb` is absent in `--lod-dir` |
| `--mode <in-memory\|mmap>` | `in-memory` | Engine execution mode (`mmap` requires compiled `.fgb`) |
| `--cache-mb <MiB>` | `64` | Shared weighted LRU geometry cache budget in MiB across `mmap` primary and extensions (`0` disables caching) |
| `--i18n <DIR>` | None | Language pack directory (`manifest.json` + `<lang>.json`); repeatable and merged transactionally |
| `--extension <PATH>` | None | Attach a read-only ADM4–ADM5 extension `.fgb` shard (auto-loads sibling `.tbidx`); repeatable (Last-Wins) |
| `--extension-dir <DIR>` | None | Discover and attach all `.fgb` extension shards in `<DIR>` (respects `extensions.json`) |
| `--cors` | `false` | Enable permissive CORS headers for browser map clients |
| `-H, --host <ADDR>` | `127.0.0.1` | Bind IP address |
| `-p, --port <PORT>` | `8080` | Bind TCP port |

### 6.2 `terrabound-cli` Subcommands & Flags

All subcommands share dataset flags: `-d/--data <PATH>`, `--release <MANIFEST>`, `--mode <in-memory|mmap>`, `--cache-mb <MiB>`, repeatable `--i18n <DIR>`, repeatable `--extension <PATH>`, `--extension-dir <DIR>`.

| Subcommand | Specific Flags |
| --- | --- |
| `resolve` | `--lon <F64>` (required), `--lat <F64>` (required), `--coord <wgs84\|cgcs2000\|gcj02\|bd09>` (`wgs84`), `--snap <true\|false>` (`true`), `--snap-threshold <METERS>` (`50000`), `--lang <LOCALE>`, `--json` |
| `boundary` | `--stable-id <ID>`, `--adm0 <ISO2>`, `--code-scheme <SCHEME>`, `--code <CODE>`, `--name <NAME>`, `--adm1`..`--adm5 <STR>`, `--bbox <MIN_LON,MIN_LAT,MAX_LON,MAX_LAT>`, `--max-level <0..5>`, `--coord <wgs84\|cgcs2000\|gcj02\|bd09>` (`wgs84`), `--output-coord <wgs84\|cgcs2000\|gcj02\|bd09>` (`wgs84`), `--geojson`, `--geom-only`, `-o/--output <PATH>` |
| `convert` | `--lon <F64>` (required), `--lat <F64>` (required), `--from <wgs84\|cgcs2000\|gcj02\|bd09>` (required), `--to <wgs84\|cgcs2000\|gcj02\|bd09>` (required), `--json` (dataset flags not required) |
| `info` | Prints source path, engine mode, polygon count, attached extension shard/feature summary, loaded languages, bounding box, and open duration |
| `bench` | `-i/--iterations <N>` (default `5000`, must be `>= 1`); prints QPS and Avg/P50/P90/P99 latencies |
