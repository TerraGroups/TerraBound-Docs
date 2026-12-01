---
title: "ETL & Boundary Stitching"
description: "WOF downloader, permissive polygon backfill, Tianditu authoritative China overlay replacement, custom adm4, and disputed border clipping."
weight: 20
---

This directory contains all scripts for downloading Who's On First (WOF) boundaries, backfilling missing WOF polygons, building administrative parent hierarchies, and converting or stitching custom GIS GeoJSON datasets into TerraBound Schema 1 GeoJSON (`EPSG:4326`).

For `.fgb` compilation, topology auditing, and i18n dictionary generation, see [FGB Compiler, Topology Audit & Packaging](../../engine/fgb-compiler-and-audit/) and [Multi-Language Dictionaries (i18n)](../i18n-dictionaries/).

---

## 1. Script Reference & Complete CLI Parameters

Install dependencies first:

```bash
pip install -r etl/requirements.txt
```

### 1.1 `downloader.py` — WOF Multi-Threaded Resumable Downloader

Downloads country-level (`whosonfirst-data-admin-<iso>-latest.db.bz2`) or global (`whosonfirst-data-admin-latest.db.bz2`) SQLite bundles from WOF mirrors using HTTP `Range` chunked parallelism with ETag/Last-Modified binding, per-chunk SHA-256 resume ledgers, and atomic `.bz2` decompression. Countries listed in `compliance.mandatory_excluded_countries` are skipped automatically with a compliance notice.

```bash
# Preview planned downloads without network transfer
python etl/downloader.py --countries FR DE JP --dry-run

# Download and extract specific countries (space- or comma-separated)
python etl/downloader.py --countries FR DE JP --extract

# Download all target_countries configured in etl/config.json
python etl/downloader.py --batch --extract
```

| Option | Default | Description |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | Path to ETL JSON configuration file |
| `--country <ISO2>` | None | Download a single ISO 3166-1 alpha-2 country bundle (e.g. `FR`, `JP`, `US`) |
| `--countries <ISO2 ...>` | None | Space- or comma-separated ISO2 country codes (e.g. `--countries FR DE JP` or `--countries FR,DE,JP`) |
| `--batch` | `false` | Download all countries listed in `download.target_countries` in config |
| `--global` | `false` | Download the full global admin SQLite bundle (`~8.6 GB` compressed) |
| `--workers <1..64>` | `16` | Number of parallel HTTP `Range` worker threads |
| `--chunk-size <1..64>` | `4` | Parallel download chunk size in MiB |
| `--output-dir <DIR>` | `download.output_dir` (`data/wof_raw`) | Destination directory for `.db.bz2` and extracted `.db` files |
| `--mirror <URL>` | `mirrors.default` | Override WOF SQLite base mirror URL |
| `--force` | `false` | Re-download and re-extract even if target files already exist |
| `--extract` | `download.auto_extract_bz2` | Automatically decompress downloaded `.db.bz2` into `.db` |
| `--dry-run` | `false` | Print resolved URLs and target paths without making network requests |

---

### 1.2 `hierarchy_manager.py` — Custom Overlay Hierarchy Builder

Reads enabled `custom_overlays` from config and links district/city/province features into a verified hierarchy JSON (`code_prefix`, `parent_field`, or `spatial_join`). Note: running this standalone is optional because `stitcher.py` automatically builds the hierarchy in memory if `hierarchy_output` does not exist on disk.

```bash
python etl/hierarchy_manager.py --config path/to/config.json --root path/to/data_root
```

| Option | Default | Description |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | Path to ETL JSON configuration file |
| `--root <DIR>` | Repository root | Base directory used to resolve relative `layers.*` and `hierarchy_output` paths |
| `--overlay-id <ID>` | All enabled overlays | Build only the overlay whose `custom_overlays[].id` matches `<ID>` |
| `--allow-partial-layers` | `false` | Force building hierarchy with available layers when some configured layer files are missing (prints impact warning) |

---

### 1.3 `backfill_boundaries.py` — Supplemental Polygon Backfill for WOF Gaps

Optional helper for global WOF builds where certain WOF county/region records only have Point geometries, or where a country (`KO`/`XK`) lacks an Admin-0 polygon. Sources run in order — (1) a local permissive GeoJSON folder, (2) Natural Earth 10m Admin-0/Admin-1 (`CC0`), (3) geoBoundaries `gbOpen` gated on `boundaryLicense`, (4) optional OSM Overpass (`ODbL`, off by default) — and each stage only fills `wof_id`s earlier stages left empty. Every polygon passes `check_geometry` and is written to `supplemental_boundaries.json` (consumed by `stitcher.py`) with `source` and `license` fields.

> **ODbL v1.0 Share-Alike Warning & Permissive Alternatives**:
> - Country-level (`by_country`: `KO`/`XK`) polygons come from **Natural Earth 10m (`CC0`)**. `BQ` and `SJ` are merged into the Netherlands/Norway in Natural Earth 10m and have no standalone Admin-0, so no polygon is produced for them.
> - Subnational (`by_wof_id`) polygons come from permissive sources only by default. Measured on 2026-11-27 against the full 472-record gap list (235 outside the excluded `TW`/`HK`): local curated layers filled 153 (HDX COD-AB `CC BY-IGO`, US Census TIGER Public Domain, Géorep / IGN Licence Ouverte, French Polynesia `CC-BY`), geoBoundaries 44 and Natural Earth Admin-1 4, for 201 total. The 34 in-scope records still unfilled have no permissive source (e.g. `LS` constituencies, pre-1995 `AM` raions, `TT` wards, `TK` atolls, and WOF records tagged with the wrong country); `stitcher.py --fallback-missing-counties` covers them with WOF's native parent polygons. Per-source counts, licenses, attribution lines and the full list: [`data/PROVENANCE.md`](../provenance-license/).
> - `osm:*` (`ODbL v1.0`) records are written only with `--enable-osm` (or `compliance.source_switches.osm=true`); shipping them in a distributed `.fgb` makes that bundle an ODbL **Derivative Database** (the MIT engine/SDK and host code are never affected). **With OSM disabled, the script automatically drops existing `osm:*`/`ODbL` entries from `--output`** — otherwise they would hold their `wof_id`s, block permissive sources, and then be discarded by `stitcher.py`. Do **not** use GADM (`gadm.org`) in commercial builds (non-commercial license).

```bash
# Fetch the curated permissive layers declared in config.json (HDX COD-AB, TIGER, Géorep, IGN, ...)
python etl/fetch_permissive_boundaries.py

# Default permissive run (local curated layers + Natural Earth 10m CC0 + license-gated geoBoundaries gbOpen; OSM disabled)
python etl/backfill_boundaries.py \
  --gaps data/wof_raw/wof_boundary_gaps.json \
  --local-backfill-dir data/wof_raw/permissive_boundaries \
  --output data/wof_raw/supplemental_boundaries.json

# Optional: extract/refresh Point-only gaps from a WOF archive and strip legacy OSM/ODbL entries
python etl/backfill_boundaries.py \
  --extract-gaps-from data/wof_raw/whosonfirst-data-admin-latest.tar \
  --gaps data/wof_raw/wof_boundary_gaps.json \
  --purge-osm \
  --output data/wof_raw/supplemental_boundaries.json
```

| Option | Default | Description |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | ETL JSON configuration (`compliance.source_switches.osm` defaults to `false`) |
| `--gaps <PATH>` | `data/wof_raw/wof_boundary_gaps.json` | Input JSON listing `point_records` (`wof_id`, `wd_id`, `placetype`, `iso_country`, `name`, `coords`) |
| `--extract-gaps-from <PATH>` | None | Scan a WOF `.db` or `.tar*` archive to generate/refresh `--gaps` before backfilling |
| `--local-backfill-dir <DIR>` | None | Folder of permissive `<ISO2>_*.geojson` files, usually the output of `fetch_permissive_boundaries.py`. Its `sources.json` manifest supplies each file's `source`, `license` and `placetypes`; files whose manifest license fails the gate are skipped, and files without a manifest entry are tagged `local_verified_permissive` |
| `--output <PATH>` | `data/wof_raw/supplemental_boundaries.json` | Output JSON (`by_wof_id` and `by_country`) consumed by `stitcher.py` |
| `--enable-geoboundaries` / `--disable-geoboundaries` | `true` (from config) | Toggle geoBoundaries `gbOpen` API backfill (strictly gated to `CC BY 4.0` / `CC0` / `Public Domain` via `boundaryLicense`) |
| `--enable-natural-earth` / `--disable-natural-earth` | `true` (from config) | Toggle Natural Earth 10m Admin-0 (`KO`/`XK`) & Admin-1 (`region` gaps) `CC0` backfill |
| `--enable-osm` / `--disable-osm` | `false` (from config) | Toggle optional `ODbL-1.0` OpenStreetMap Overpass backfill |
| `--purge-osm` | `false` | Remove existing `osm:*` / `ODbL` entries from `--output` before saving (automatic when OSM is disabled; use with OSM enabled to force a refetch) |
| `--rebuild` | `false` | Ignore the existing `--output` and rebuild every entry from the enabled sources (use after adding or changing sources) |
| `--cache-dir <DIR>` | `data/wof_raw/.backfill_cache` | Disk cache of downloaded Natural Earth / geoBoundaries responses; delete it to refresh upstream data |
| `--no-cache` | `false` | Always download instead of using `--cache-dir` |
| `--batch-size <N>` | `30` | Number of Wikidata QIDs queried per Overpass request (when `--enable-osm` is active) |

Matching guards apply to every source:

- A polygon is never assigned to two records.
- A polygon lying mostly inside a different Natural Earth country is rejected. Territories folded into their sovereign, such as `GP` in France, count as the same country.
- Records with an empty WOF country get one inferred from Natural Earth Admin-0; a curated per-country file with a same-named polygon within ~11 km overrides it.
- Inferred-country records need a Wikidata, ISO, or name match.
- A plain nearest-polygon match is allowed only for curated per-country files.

#### `fetch_permissive_boundaries.py` — Curated Permissive Layers for `--local-backfill-dir`

The script downloads the sources declared in `compliance.permissive_backfill.local_sources[]` of `etl/config.json`. It writes them to `data/wof_raw/permissive_boundaries/<ISO2>_<id>.geojson`, with properties `name`, `names` and `country_code`, plus a `sources.json` manifest recording the license, attribution, URL and retrieval time.

A source whose declared `license` fails the permissive gate is refused before anything is downloaded. Shapefiles are read without GDAL (`shapefile_lite.py`: geographic, Web Mercator and Transverse Mercator/UTM `.prj`).

```bash
python etl/fetch_permissive_boundaries.py --list                       # show configured sources
python etl/fetch_permissive_boundaries.py                              # fetch all enabled sources
python etl/fetch_permissive_boundaries.py --only hdx_cod_ab_kir_adm2   # refetch one source
```

| Source key | Description |
| --- | --- |
| `id`, `iso2`, `license`, `attribution` | Required. `license` must pass the permissive allow-list |
| `provider` | `hdx_cod_ab` (`dataset`, `format`, `layer` regex picking the member in the zip), `arcgis_query` (`url`, optional `where` / `params`), `geojson_url` (`url`), or `zip_url` (`url`, `layer`) |
| `name_fields` | Attribute names tried in order for the feature name |
| `exclude_name_regex` | Drop features whose name matches (e.g. TIGER "County subdivision not defined" water polygons) |
| `dissolve_by` / `dissolve_name` | Merge features sharing an attribute, or merge everything into one named feature |
| `extra_dissolves` | `{new name: [member names]}`: also emit the union of those features (e.g. `Tarawa` from three council areas) |
| `placetypes` | WOF placetypes the layer may fill (default `["region", "county"]`) |
| `enabled` | `false` skips the source |

| Option | Default | Description |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | ETL configuration |
| `--output <DIR>` | `data/wof_raw/permissive_boundaries` | Output folder (pass it to `backfill_boundaries.py --local-backfill-dir`) |
| `--only <ID ...>` | all | Restrict to these source ids; other manifest entries are kept |
| `--list` | — | List configured sources and exit |

---

### 1.4 `stitcher.py` — Schema 1 Converter & Policy-Masked WOF Stitcher

Converts custom GIS GeoJSON overlays and/or WOF `.db`/`.tar*` archives into validated Schema 1 GeoJSON (`EPSG:4326`), writing atomically via a temporary file so failed runs never corrupt existing outputs. Any invalid polygon reports its exact `stable_id` and `source_id`.

```bash
# Mode 1: Standalone custom GeoJSON -> Schema 1 (no --wof-source or --policy-mask required)
python etl/stitcher.py \
  --config my-import/overlay_config.json \
  --root my-import \
  --output target/custom_schema1.geojson

# Mode 2: Pure WOF -> Schema 1 (when mandatory_excluded_countries=[] in config; no --policy-mask required)
python etl/stitcher.py \
  --config wof_only_config.json \
  --wof-source data/wof_raw/whosonfirst-data-admin-fr-latest.db \
  --output target/fr_schema1.geojson

# Mode 3: Full global WOF + local authoritative overlays + policy mask clipping
python etl/stitcher.py \
  --config path/to/enabled_config.json \
  --wof-source data/wof_raw/whosonfirst-data-admin-latest.tar \
  --policy-mask path/to/reviewed-wgs84-mask.geojson \
  --clip-policy-overlap \
  --repair-wof \
  --fallback-missing-counties \
  --output data/stitched_global_l2.geojson
```

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `--config <PATH>` | No | `etl/config.json` | Path to ETL JSON configuration file |
| `--root <DIR>` | No | Repository root | Base directory for resolving relative paths in `custom_overlays` and `stitcher.output_geojson_path` |
| `--wof-source <PATH>` | Optional if `custom_overlays` enabled | None | Extracted WOF `.db` SQLite file or `.tar`/`.tar.bz2`/`.tar.gz`/`.tgz` archive |
| `--output <PATH>` | No | `stitcher.output_geojson_path` | Destination Schema 1 GeoJSON path |
| `--policy-mask <PATH\|auto>` | Required if `mandatory_excluded_countries` non-empty | None | Pass `auto` to union enabled `custom_overlays` into the mask automatically, or supply a reviewed WGS-84/CGCS2000 Polygon/MultiPolygon GeoJSON mask |
| `--clip-policy-overlap` | No | `false` | Geometrically subtract `--policy-mask` (`geom.difference(mask)`) from overlapping overseas WOF faces instead of aborting on overlap |
| `--min-clipped-ratio <0.0..1.0>` | No | `0.0` | When `--clip-policy-overlap` is active, drop cut fragments/features whose `remaining_area / original_area` falls below this ratio (e.g. `0.05` drops <5% border slivers while preserving untouched islands) |
| `--min-sliver-area <DEG2>` | No | `0.0` | When `--clip-policy-overlap` is active, drop newly severed border-cut polygon crumbs smaller than `<DEG2>` square degrees (e.g. `1e-5`), without affecting untouched offshore islands |
| `--allow-partial-layers` | No | `false` | When some configured `custom_overlays` layer files are missing, default behavior blocks and prompts to supply them; pass this flag to print hierarchy impact warnings and force continuation |
| `--repair-wof` | No | `false` | Sanitize rings, split antimeridian-crossing geometries, and repair minor self-intersections in raw WOF tar inputs (skipping unrepairable records) |
| `--supplemental-boundaries <PATH>` | No | `data/wof_raw/supplemental_boundaries.json` (if present) | Optional JSON from `backfill_boundaries.py` supplying polygons for Point-only WOF records and missing countries |
| `--enable-osm` / `--disable-osm` | No | `compliance.source_switches.osm` (`false`) | Allow or exclude `ODbL-1.0` `osm:*` entries inside `--supplemental-boundaries` (permissive Natural Earth / geoBoundaries entries are always kept) |
| `--fallback-missing-counties` | No | `false` | For WOF tar inputs, emit `macrocounty` → `region` → `country` polygons for countries that have no `county` polygons. For countries touched by `--supplemental-boundaries` (often only partly covered by backfilled counties), every coarser level is emitted as the residual that finer levels leave uncovered (slivers dropped), so partial backfill never opens holes |
| `--quantize <DECIMALS>` | No | Disabled | Currently disabled (raises `ValueError`) pending shared-boundary metric validation; keep omitted for lossless `f64` coordinates |

---

## 2. Configuration File Schema (`etl/config.json`)

### 2.1 `compliance`
- `mandatory_excluded_countries` (`string[]`): ISO2 country/region codes whose geometries are excluded from WOF (e.g., `["CN", "TW", "HK", "MO"]`). When `--wof-source` is provided, WOF records for these codes are still indexed by `WofEnrichmentIndex` (matching by code → normalized name → spatial overlap) to enrich `custom_overlays` with multilingual names and `wd:id`/`gn:id` concordances.

### 2.2 `custom_overlays[]`

| Key | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | `string` | Yes | Unique overlay identifier (e.g. `"china_tianditu"`, `"sg_ura"`) |
| `enabled` | `bool` | No | Active flag (`true` by default; `false` in repo default config so clean checkouts do not require unbundled local files) |
| `country_code` | `string` | Yes | 2-letter uppercase ISO 3166-1 alpha-2 code |
| `country_name` | `object` | No | `{"zh": "...", "en": "..."}` |
| `code_scheme` | `string` | No | Code scheme identifier for `adm1`–`adm3` (default `"local"`) |
| `township_code_scheme` | `string` | No | Code scheme identifier for `adm4` townships/subdistricts (defaults to `"gb10114"` when `code_scheme == "gb2260"`, otherwise `code_scheme`) |
| `source_prefix` / `stable_id_prefix` | `string` | No | Prefixes for `source_id` (`"<source_prefix>:<code>"`) and `stable_id` (`"<stable_id_prefix><code>"`) |
| `adapter` | `string` | No | Adapter name; when omitted, auto-resolves by `country_code` (e.g. `CN` → `china_gb2260`, falling back to generic `"default"`) |
| `layers.province` / `city` / `district` / `township` | `string` | At least one required | Relative paths (from `--root`) to WGS-84/CGCS2000 GeoJSON layers (`township` aliases: `subdistrict`, `adm4`) |
| `allow_partial_layers` / `strict_layers` | `bool` | No | Incomplete configured layers fail fast by default with a completion prompt & impact summary; set `"allow_partial_layers": true` (or CLI `--allow-partial-layers`) to warn and force build |
| `fields.code` / `fields.name` | `string` | Yes | GeoJSON `properties` keys for administrative code and primary name |
| `fields.name_lang` | `string` | No | Language of `fields.name` (`"zh"`, `"en"`, or `"local"`, default `"local"`) |
| `fields.name_zh` / `name_en` / `name_local` | `string` | No | Optional explicit property keys for Chinese, English, and local names |
| `fields.province_code` / `city_code` / `district_code` | `string` | No | Parent code property keys (`parent_field` mode or inline parent synthesis when parent layer files are absent) |
| `fields.province_name` / `city_name` / `district_name` | `string` | No | Optional inline parent name property keys (e.g. GADM `NAME_1`/`NAME_2`, HDX `ADM1_EN`, Japan MLIT `N03_001`) used to synthesize missing parent tiers |
| `hierarchy_strategy` | `object` | No | `{"type": "code_prefix", "province_prefix_len": 2, "city_prefix_len": 4, "district_prefix_len": 6, "code_length": 6, "pad_char": "0"}`, `{"type": "parent_field"}`, or `{"type": "spatial_join"}` |
| `hierarchy_output` | `string` | No | Optional path to cache generated hierarchy JSON |

### 2.3 Universal Partial-Layer Handling & Pluggable Country Adapters (`etl/adapters/`)

#### (1) Universal Incomplete-Layer Prompt & Forced Continuation (All Countries)
For **every** country or region (`CN`, `JP`, `FR`, `US`, `DE`, etc.), when some layer files configured under `custom_overlays[].layers` are missing on disk:
1. **Default Fail-Fast Prompt**: `stitcher.py` and `hierarchy_manager.py` stop with an actionable error listing the missing file paths, the exact impact on `adm1`–`adm4` hierarchy depth, and how to force continuation.
2. **Forced Continuation (`--allow-partial-layers`)**: Passing `--allow-partial-layers` (or `"allow_partial_layers": true`) prints a prominent impact warning and degrades cleanly using a **4-stage universal parent/leaf fallback chain**:
   - **① Inline Parent Property Synthesis** (all countries): Synthesizes missing `adm1`/`adm2`/`adm3` units from inline fields (`province_code` + `province_name`, etc.) when present in the leaf GeoJSON;
   - **② Country Adapter Reference Table**: Queries `adapter.builtin_provinces()` if implemented by the country's adapter;
   - **③ WOF Spatial Recovery** (all countries): When `--wof-source` is supplied, spatially recovers missing `adm1` (`region`) units and concordances from WOF;
   - **④ Leaf Tier Degradation**: Emits leaf polygons from the finest available layer (`township` → `adm4`, `district` → `adm3`, `city` → `adm2`, `province` → `adm1`).

#### (2) Writing Dedicated Country/Region Adapter Files (`etl/adapters/<country>.py`)
`downloader.py`, `hierarchy_manager.py`, and `stitcher.py` are **100% country-agnostic**. Any country- or region-specific rule **must live in a dedicated file under `etl/adapters/`** (modeled after [`adapters/china.py`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/adapters/china.py)):
- Create `etl/adapters/<country>.py` subclassing `OverlayAdapter`—[`adapters/__init__.py`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/adapters/__init__.py) auto-discovers all modules via `pkgutil` with zero changes to core ETL scripts.
- Set `name = "<adapter_name>"` and `country_codes = ("<ISO2>", ...)` (auto-selected whenever an overlay's `country_code` matches and `"adapter"` is omitted).
- Override only the hooks your country needs:
  - `should_skip_feature(props, geometry)` — skip non-administrative records (e.g., decorative boundary lines);
  - `normalize_code(raw_code, level)` / `default_township_scheme(base_scheme)` — code normalization & default `adm4` code scheme;
  - `is_province_level_city(code, province_code, props)` — detect top-level municipalities/capital districts inside a `city` layer;
  - `infer_parents(...)` / `infer_township_parents(...)` — country-specific prefix parent rules;
  - `builtin_provinces()` — optional built-in `ADM1` reference table when `layers.province` is absent;
  - `fallback_english_name(local_name, level)` / `normalize_match_name(name, level)` — romanization fallback and suffix stripping for WOF matching.

### 2.4 Recommended: Replacing Default WOF China Boundaries with Tianditu Data

WOF's default China polygons do not meet Chinese regulatory mapping standards or latest county boundary revisions. **Before building a China or global dataset for production, we recommend downloading authoritative province/city/county GeoJSON layers from Tianditu's "行政区划可视化" portal yourself to replace WOF's default China map**:

1. **Download Tianditu GeoJSON Layers**:
   Visit the National Platform for Common Geospatial Information Services (Tianditu) → **行政区划可视化** (https://cloudcenter.tianditu.gov.cn/administrativeDivision/) and download the province, prefecture-city, and county/district GeoJSON files into the paths pre-configured in [`etl/config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/config.json) (`data/` is git-ignored):
   - `data/China/Tianditu/中国_省.geojson`
   - `data/China/Tianditu/中国_市.geojson`
   - `data/China/Tianditu/中国_县.geojson`
   > Note: Tianditu exports CGCS2000 (`EPSG:4490`), which is directly accepted alongside `EPSG:4326` by `stitcher.py`; the `china_gb2260` adapter automatically skips non-polygon `"境界线"` boundary-line features and normalizes `156`-prefixed codes.
2. **Enable `china_tianditu` in Config**:
   Copy [`etl/config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/config.json) to a local build config (e.g. `temp/tianditu_config.json`) and set `"enabled": true` on the `"id": "china_tianditu"` entry (keeping `compliance.mandatory_excluded_countries: ["CN", "TW", "HK", "MO"]`).
3. **Run Stitching & Build `L0`–`L3` `.fgb` Files**:
   ```bash
   # Option A: China-only authoritative dataset (no WOF download needed)
   python etl/stitcher.py \
     --config temp/tianditu_config.json \
     --output data/stitched_global_l2.geojson

   # Option B: Global WOF + Tianditu China replacement (--policy-mask auto unions the provincial layer automatically)
   python etl/stitcher.py \
     --config temp/tianditu_config.json \
     --wof-source data/wof_raw/whosonfirst-data-admin-latest.tar \
     --policy-mask auto \
     --clip-policy-overlap \
     --min-clipped-ratio 0.05 \
     --min-sliver-area 1e-5 \
     --repair-wof \
     --fallback-missing-counties \
     --output data/stitched_global_l2.geojson

   # Compile shared data/lods/boundaries.fgb..boundaries_l0.fgb using TerraBound's FGBbuilder
   python ../TerraBound/tools/run_builder.py --input data/stitched_global_l2.geojson --lod-dir data/lods
   ```

4. **What If Only a Subset of the 3 Tianditu Files (`省` / `市` / `县`) Was Downloaded?**
   Each of Tianditu's three files—`中国_省.geojson` (34 provincial faces), `中国_市.geojson` (388 prefecture/municipality/SAR/provincial-direct faces), and `中国_县.geojson` (2,890 county/district faces)—is a **complete, gap-free national partition** at its own tier.
   - **Default Behavior**: If `config.json` lists all 3 layers and some files are missing, `stitcher.py` **stops and prompts you to download the missing file(s)** while printing the exact impact if skipped.
   - **Forced Continuation**: If you accept the trade-off, pass **`--allow-partial-layers`** (no need to edit `layers` in `config.json`) to print the impact warning and proceed:

   | Downloaded Files | How to Proceed | Resulting Hierarchy & Impact | `--policy-mask auto` Source |
   | --- | :---: | --- | --- |
   | **`省` + `市` + `县`** (Recommended) | Normal run | Full **`adm0 -> adm1 (Province) -> adm2 (City) -> adm3 (County)`**, zero degradation | `中国_省.geojson` (~`0.1 s` union) |
   | **Only `中国_县.geojson`** (missing `省`, `市`) | `--allow-partial-layers` | Full **`adm3` county precision** + built-in 34 **`adm1` provinces** from `china.py`; **Impact**: intermediate `adm2` is `null`, slower auto-mask union | Falls back to `中国_县.geojson` |
   | **`市` + `县`** (missing `中国_省.geojson`) | `--allow-partial-layers` | **`adm1 -> adm2 -> adm3` preserved** via built-in 34-province table; **Impact**: auto-mask unions `市` instead of `省` | Falls back to `中国_市.geojson` |
   | **`省` + `县`** (missing `中国_市.geojson`) | `--allow-partial-layers` | `adm1` + `adm3` populated; **Impact**: intermediate `adm2` is `null` | `中国_省.geojson` |
   | **Only `中国_市.geojson`** (or **`省` + `市`**, no `县`) | `--allow-partial-layers` | **Impact**: no `adm3` county precision; finest resolution degrades to `adm2` (`resolved_level = 2`, municipalities/SARs at `adm1`) | `中国_省.geojson` or `中国_市.geojson` |
   | **Only `中国_省.geojson`** (no `市`, `县`) | `--allow-partial-layers` | **Impact**: no `adm2`/`adm3` precision; finest resolution degrades to `adm1` (`resolved_level = 1`) | `中国_省.geojson` |
   | **0 files downloaded** | Always blocked | Raises `FileNotFoundError` even with `--allow-partial-layers` | — |

---

## 3. Importing & Loading Custom `adm4` (Township / Subdistrict) Data

Standard WOF `admin` bundles only go down to `adm3` (County / District). However, TerraBound supports custom `adm4` (Township / Subdistrict / Commune / Street) end-to-end across ETL, `.fgb` compilation, `InMemoryEngine` & `MmapEngine`, HTTP/CLI, C FFI, Python SDK, and `i18n` language packs.

### 3.1 How to Import & Load `adm4`

1. **Via `stitcher.py` (`layers.township` / `subdistrict` / `adm4`)**:
   Add `layers.township` to `custom_overlays[]`. You can import `adm4` for an **entire country** or **only for selected cities/provinces** alongside national `adm3` districts—when both `layers.district` and `layers.township` are configured, `stitcher.py` automatically suppresses parent `district` polygons that have child townships (preventing duplicate overlapping parent+child polygons) while keeping `adm3` leaf polygons for uncovered districts:

   ```json
   {
     "compliance": { "mandatory_excluded_countries": [] },
     "custom_overlays": [
       {
         "id": "cn_shenzhen_adm4",
         "enabled": true,
         "country_code": "CN",
         "country_name": { "zh": "中国", "en": "China" },
         "code_scheme": "gb2260",
         "township_code_scheme": "gb10114",
         "source_prefix": "custom",
         "stable_id_prefix": "CN_",
         "adapter": "china_gb2260",
         "layers": {
           "province": "provinces.geojson",
           "city": "cities.geojson",
           "district": "districts.geojson",
           "township": "townships.geojson"
         },
         "fields": { "code": "code", "name": "name", "name_lang": "zh" },
         "hierarchy_strategy": { "type": "code_prefix" }
       }
     ]
   }
   ```

   Then compile and load exactly like any other dataset:
   ```bash
   python etl/stitcher.py --config adm4_config.json --root my-data --output target/adm4_schema1.geojson
   python ../TerraBound/tools/run_builder.py --input target/adm4_schema1.geojson --lod-dir data/lods
   ```

2. **Via Direct Schema 1 GeoJSON**:
   Populate `properties.adm4` (`{"stable_id": "...", "code_scheme": "...", "code": "...", "name": {"zh": "...", "en": "..."}}`) directly in Schema 1 GeoJSON and pass it to `run_builder.py` / `terrabound-FGBbuilder`.

3. **Runtime Query Behavior**:
   - `resolve` returns `resolved_level: 4`, `adm4`, 5-element `hierarchy_codes`, and `display_names.adm4`.
   - `boundary` supports `--adm4 <CODE_OR_NAME>`, short-name matching (e.g., `"粤海街道"` → `"粤海"`, `"Yuehai Subdistrict"` → `"Yuehai"`), hierarchical disambiguation (`"南山区粤海街道"`), and upward dissolve (`terrabound-FGBbuilder --max-level 3` dissolves `adm4` faces cleanly into `adm3` districts).

### 3.2 Engineering & Operational Risks of `adm4`

Before deploying `adm4` at national or global scale, evaluate these five trade-offs:
1. **10x+ Polygon Count, File Size & Build Time**: Adding national street/township polygons typically multiplies feature counts by `10x–15x` (e.g., ~2,890 counties → ~40,000+ townships/subdistricts in China), increasing `.fgb` size, `FGBbuilder` topological simplification/dissolve time, and `in-memory` RAM usage. **Always use `--mode mmap` in production** when serving large `adm4` `.fgb` files.
2. **`L2` Mid-Zoom LOD Payload Size**: In `--lod-dir`, `L2` (`8 <= zoom < 12`, tolerance `0.001°`) uses `max_level = None` by default, meaning simplified `adm4` polygons remain in `boundaries_l2.fgb`. For dense national `adm4` datasets, consider serving viewport queries with `max_level=3` at mid zooms or building a dissolved `adm3` tier (`--max-level 3 --simplify 0.001`).
3. **Cross-Source Parent/Child Slivers & Gaps**: If `layers.township` comes from a different survey vintage or vendor than neighboring `layers.district` polygons in a partial `adm4` build, micro-gaps or micro-overlaps can appear along district boundaries:
   - Micro-overlaps resolve deterministically to `adm4` (`resolved_level 4 > 3`).
   - Micro-gaps fall back to `NearestSnap` when `allow_snap=true`, or return `NoMatch` when `allow_snap=false`. Audit custom outputs with `../TerraBound/tools/check_geometry.py`.
4. **High Administrative Churn**: Subdistricts (`街道` / `镇` / `乡`) split, merge, and re-code far more frequently than county (`adm3`) boundaries, requiring more frequent data refresh cycles to prevent stale codes.
5. **Sparse External Multilingual Coverage**: Public global gazetteers (WOF, CLDR, Wikidata, GeoNames) rarely carry translations for `adm4` units across 30+ languages; external `i18n` packs will predominantly fall back to Pinyin / `english_fallback` or `transliteration` unless translations are supplied in custom properties or `overrides`.

---

## 4. Authoritative Custom Overlays & Disputed Territory Handling (e.g., China vs. India)

When replacing WOF boundaries with an authoritative national dataset (such as China's authoritative boundaries), cross-border disputed areas with neighboring countries (e.g., India `IN`, Bhutan `BT`, Pakistan `PK`) are governed deterministically by three settings in `stitcher.py`:

### 4.1 Three-Step Stitching & Clipping Pipeline

1. **Country Geometry Replacement (`compliance.mandatory_excluded_countries`)**:
   All WOF geometries tagged with excluded ISO codes (e.g., `["CN", "TW", "HK", "MO"]`) are discarded; only their names and Wikidata/GeoNames IDs are indexed for metadata enrichment, and the country's geometry comes **100% from `custom_overlays`**.
2. **Spatial Boolean Subtraction (`--policy-mask` + `--clip-policy-overlap`)**:
   Every remaining overseas WOF polygon is checked against `--policy-mask` (typically the outer coverage union of your authoritative national boundary):
   - **Without `--clip-policy-overlap`**: Any positive-area overlap immediately aborts `stitcher.py` with `ValueError: Overseas face overlaps policy coverage: <stable_id>`.
   - **With `--clip-policy-overlap`**: Overseas WOF polygons are **geometrically subtracted by the mask (`clipped = wof_geom.difference(policy_mask)`)**.
     - Overseas polygons completely inside the authoritative mask vanish (`area == 0`) and are dropped.
     - Overseas polygons straddling the mask boundary have their overlapping portion inside the mask cut away along the exact mask border, keeping only the exterior non-overlapping part.
3. **Border Digitization Sliver Filtering (`--min-clipped-ratio`, e.g. `0.05`)**:
   Because WOF polygons and authoritative national masks come from different digitization sources, an overseas district that lies 98%–99% inside the mask (such as WOF's rough `Tawang` polygon slightly bulging across the Bhutan/foothill edge outside the mask) can leave behind a tiny `1%–2%` sliver outside the mask after `geom.difference(mask)`. Passing `--min-clipped-ratio 0.05` drops any clipped fragment whose remaining area is `< 5%` of its original WOF polygon area.

### 4.2 What Queries Return After Stitching (China vs. India Example)

- **Point Lookup (`resolve`) in Disputed Regions**:
  Coordinates inside South Tibet / 藏南 (e.g., Cona / Tawang `91.86°E, 27.58°N`) or Aksai Chin (`79.0°E, 35.0°N`) match **exclusively `CN`** (`Exact`, e.g., `CN_540530` Tsona City / `CN_653221` Hotan County). Because overlapping `IN` geometry was subtracted, there is **zero polygon overlap** between `CN` and `IN`.
- **Querying India's Boundary (`boundary --adm0 IN` at `L0`..`L3`)**:
  - Returns **India's clipped boundary with all territory inside `--policy-mask` excised**.
  - Because `terrabound-FGBbuilder --lod-dir` dissolves `L1` (state) and `L0` (country, `lod0:IN`) bottom-up from `L3`, India's `L0` national outline also excludes Aksai Chin and South Tibet, abutting China's authoritative southern border seamlessly.
- **Point Lookup Inside Cross-Border Micro-Seams (`allow_snap = true` vs `allow_snap = false`)**:
  - When sliver pruning leaves a narrow unclaimed micro-seam (tens to hundreds of meters wide) between two countries' polygons:
    - **Default mode (`allow_snap = true`)**: Snaps to the nearest polygon edge (`match_type: "nearest_snap"`).
    - **Strict exact mode (`allow_snap = false`)**: When polygons from at least two distinct `adm0.code` countries lie within `2 km` of the point, the engine returns `match_type: "disputed_area"` (`stable_id: null`, `adm0.code: "ZZ"`) with `formatted_address` set to **`"<Nearest Authoritative Reference>附近，争议地区"`** (for `zh*`, e.g., `"中国西藏自治区山南市错那市附近，争议地区"`) and `formatted_address_en` set to **`"Near Tsona City, Lhoka, Tibet, China, Disputed Area"`** (preferring non-WOF authoritative overlay features as the reference landmark). Points off single-country coastlines or in open ocean still return `no_match`.
- **Important Compliance Note on Residual Attributes Outside `--policy-mask`**:
  `geom.difference(mask)` is a **purely geometric** operation—it does not rename WOF attributes on polygons (or partial districts) that lie **outside** `--policy-mask`. Consequently:
  1. Districts located south/outside of `--policy-mask` (or tiny border slivers if `--min-clipped-ratio` was set to `0.0`) remain under `adm0 = "IN"` and **retain WOF's original `adm1` / `adm3` names** (e.g., `adm1.name.en = "Arunachal Pradesh"` on non-overlapping southern districts).
  2. Always ensure your `--policy-mask` accurately covers the full authoritative national land/island scope you require, use `--min-clipped-ratio 0.05` to eliminate micro-slivers along neighboring borders, and review residual border `adm1`/`adm3` labels if your application displays foreign state names near disputed regions.
