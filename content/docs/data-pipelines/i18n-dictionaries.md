---
title: "Multi-Language Dictionaries (i18n)"
description: "Config-driven and SQLite-backed multilingual dictionary pipeline, priority tiers, and ODbL-free permissive builds."
weight: 30
---

This directory provides a **configuration-driven, fully traceable** toolchain for building, enriching, cross-verifying, and exporting multi-language administrative division packs controlled by [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json). Spatial `.fgb` files keep only geometry and base `zh`/`en`/`local` names, while runtime dictionaries are published as immutable `<lang>.json` hierarchical trees keyed by `stable_id`, accompanied by `entities_index.json`, `coverage_report.json`, `conflicts_report.json`, and SHA-256 `manifest.json`.

---

## 1. Two Supported Workflows

Depending on scale and enrichment needs, choose either the **Lightweight JSON-Direct Workflow** or the **Full SQLite Warehouse Workflow**:

### Workflow A: Lightweight JSON-Direct Build (No SQLite Warehouse Required)
Best for small/regional datasets or quick releases directly from a Schema 1 GeoJSON (or a compiled `.fgb` + WOF SQLite `.db`):

```bash
# Option A1: Build language packs directly from a Schema 1 GeoJSON (+ optional JSON caches)
python i18n/i18n_builder.py \
  --input target/fr_schema1.geojson \
  --output dist/i18n-packs

# Option A2: Bind exact entities in a compiled .fgb against raw WOF SQLite records (writes dataset-binding.json)
python i18n/prepare_release_languages.py \
  --data target/fr.fgb \
  --raw-records data/wof_raw/whosonfirst-data-admin-fr-latest.db \
  --output dist/fr-i18n
```

### Workflow B: Full SQLite-First Warehouse Pipeline (`terrabound_i18n.db`)
Best for global multi-source builds combining CLDR, GeoNames ID recovery, Wikidata labels & standard codes, Wikipedia, WOF, deterministic transliteration, OpenCC `s2hk`, and manual review overrides (with optional ODbL `dr5hn` / `osm` toggled off by default via `source_switches` in [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json)). Intermediate warehouse & caches live under `data/i18n_work/`, while final exported `<lang>.json` runtime packs live under `data/i18n/`:

```bash
# Default permissive-only end-to-end build (OSM & CSC-DB disabled by default; zero ODbL Share-Alike)
python -u i18n/run_pipeline.py \
  --db data/i18n_work/terrabound_i18n.db \
  --input data/stitched_global_l2.geojson \
  --stages init-import,cldr,enrich-ids,wikidata-standards,sitelinks,evidence,transliterate,opencc,resolve,export \
  --output data/i18n

# Optional: explicitly enable ODbL sources (`osm` and/or `dr5hn`) when ODbL obligations are acceptable
python -u i18n/run_pipeline.py \
  --db data/i18n_work/terrabound_i18n.db \
  --input data/stitched_global_l2.geojson \
  --enable-osm --enable-dr5hn \
  --stages init-import,cldr,enrich-ids,wikidata-standards,sitelinks,dr5hn,osm,evidence,transliterate,opencc,resolve,export \
  --output data/i18n
```

Optional pre-FGB step: inject verified `zh`/`en` names from `terrabound_i18n.db` back into your Schema 1 GeoJSON before compiling `.fgb` / LODs via [`apply_resolved_names.py`](#314-apply_resolved_namespy--inject-verified-zhen-names-into-geojson).

---

## 2. Configuration & Resolution Priority (`i18n/config.json`)

For every `(stable_id, lang)` pair, both `i18n_builder.py` and `db_manager.py` resolve names in the following order:
1. **Manual overrides** (`config.json` `overrides` or SQLite `manual_overrides` table).
2. **Configured `source_priority`** (defaults to `default_source_priority` in [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json)):
   `["cldr", "wikidata", "wikipedia", "wikidata_sitelink", "geonames", "dr5hn", "osm", "wof", "web_evidence", "transliteration"]`
   Every candidate must satisfy the language's `require_non_ascii` and `script_regex` guards.
3. **Fallback chain**: `english_fallback` (`language = "en"`) → `local_fallback` (`language = "local"`).

> **Environment Variables & Credentials**: Network enrichers honor `HTTP_PROXY` / `HTTPS_PROXY`. Optional credentials (`GEONAMES_USERNAME` for GeoNames REST API, `LLM_API_KEY` / `OPENAI_API_KEY` when `--enable-llm` is passed to `evidence_enricher.py`) are read from environment variables or CLI flags—never commit keys to config files.

### 2.1 Upstream Licensing, ODbL Share-Alike & Permissive-Only Commercial Builds

- **Share-Alike Warning on `osm` & `dr5hn`**: Both OpenStreetMap (`osm_enricher.py`, `source_code='osm'`) and `dr5hn/countries-states-cities-database` (`ingest_dr5hn.py`, `source_code='dr5hn'`) are licensed under **ODbL v1.0**. While ODbL never infects TerraBound's MIT engine/SDK code or your application code, publicly distributing exported `<lang>.json` packs (or `.fgb` files updated via `apply_resolved_names.py`) that contain `osm` or `dr5hn` records triggers ODbL **Derivative Database Share-Alike, Attribution, and Keep-Open** obligations on the distributed dictionary/dataset bundle. *(Note: Wikipedia text crawled by `fetch_wikipedia_places.py` / `evidence_enricher.py` carries `CC BY-SA 4.0`, whereas Wikidata labels, sitelink titles, and claims fetched via `fetch_concordance_i18n.py` / `enrich_wikidata_standards.py` are `CC0 1.0`.)*
- **Minimal Coverage Impact (<2%) & Permissive Replacements**: Across ~49,188 global entities, `dr5hn` (`0%–0.78%`) and `osm` (`0.01%–1.55%`) contribute fewer than `2%` of resolved names (`0` net loss in `en` and `fr`). To build a **100% ODbL-free permissive dictionary** (`CC0` + `CC-BY 4.0` + `Unicode License` + deterministic rules):
  1. Skip `ingest_dr5hn.py` and omit the `osm` stage in `run_pipeline.py` (`--stages init-import,cldr,sitelinks,evidence,transliterate,resolve,export`, or omit `evidence` as well for strict `CC0`/`CC-BY`/`Unicode`-only provenance) and remove `"dr5hn"` / `"osm"` from `default_source_priority` in a local copy of `config.json`.
  2. Recover missing `gn:id` / `wd:id` links and `ISO 3166-2` codes permissively using `enrich_concordances.py enrich-ids --geonames-all data/geonames/allCountries.txt --resolve-wd-from-gn --search-wikidata` (`CC-BY 4.0` + `CC0`) and `enrich_wikidata_standards.py` (`CC0`), then run `fetch_concordance_i18n.py --alternate-names data/geonames/alternateNamesV2.txt --refresh-sitelinks`, `enrich_zhhk_opencc.py` (Apache-2.0 OpenCC `s2hk` upgrade for `zh-hk`), and `transliterator.py`. (When `dr5hn_places` is absent, `fetch_wikipedia_places.py --backfill-from-wikidata` automatically queries Wikidata `P625` `CC0` coordinates directly.)
  3. If an existing `terrabound_i18n.db` already ingested `osm` or `dr5hn`, purge `DELETE FROM translations WHERE source_code IN ('osm', 'dr5hn'); DELETE FROM entity_identifiers WHERE provenance = 'osm'; DROP TABLE IF EXISTS dr5hn_places;` and re-run `transliterator.py`, `enrich_zhhk_opencc.py`, `db_manager.py resolve`, and `db_manager.py export`. See [`data/PROVENANCE.md`](../provenance-license/) for the full license matrix.

---

## 3. Complete Script & Parameter Reference (All 14 Scripts)

### 3.1 `run_pipeline.py` — SQLite Pipeline Orchestrator

Runs selected warehouse stages sequentially and logs execution runs to `pipeline_runs`.

| Option | Default | Description |
| --- | --- | --- |
| `--db <PATH>` | `data/i18n_work/terrabound_i18n.db` | SQLite warehouse file path |
| `--input <PATH>` | `temp/stitched_global_latest.geojson` | Input Schema 1 GeoJSON |
| `--output <DIR>` | `data/i18n` | Output directory for exported runtime `<lang>.json` packs |
| `--alternate-names <PATH>` | `data/geonames/alternateNamesV2.txt` | Optional offline GeoNames alternate names file passed to `sitelinks` stage |
| `--geonames-all <PATH>` | `data/geonames/allCountries.txt` | Optional offline GeoNames dump (`CC-BY 4.0`) passed to `enrich-ids` stage |
| `--stages <LIST>` | `transliterate,opencc,resolve,export` | Comma-separated subset of valid stages: `init-import`, `cldr`, `enrich-ids`, `wikidata-standards`, `sitelinks`, `dr5hn`, `osm`, `evidence`, `transliterate`, `opencc`, `resolve`, `export` (unknown stage names raise `ValueError`) |
| `--enable-osm` / `--disable-osm` | `source_switches.osm` (`false`) | Toggle optional ODbL-1.0 `osm` ingestion, resolution, and identifier export |
| `--enable-dr5hn` / `--disable-dr5hn` | `source_switches.dr5hn` (`false`) | Toggle optional ODbL-1.0 `dr5hn` (CSC-DB) ingestion and resolution |
| `--import-caches-dir <DIR>` | None | Optional directory of existing `data/i18n_work/*.json` caches to import during `init-import` |
| `--evidence-countries <ISO2,...>` | All | Optional country filter forwarded to `evidence_enricher.py` |
| `--search-entities` | `false` | Enable per-entity MediaWiki search fallback during `evidence` stage |
| `--workers <N>` | `8` | Worker thread count forwarded to `evidence_enricher.py` |

---

### 3.2 `db_manager.py` — SQLite Multilingual Warehouse CLI

Manages `terrabound_i18n.db` directly. Global options (placed before subcommand): `--db <PATH>` (default `data/i18n_work/terrabound_i18n.db`), `--config <PATH>` (default `i18n/config.json`), `--enable-osm` / `--disable-osm`, `--enable-dr5hn` / `--disable-dr5hn`.

| Subcommand & Options | Description |
| --- | --- |
| `init-import --input <GEOJSON> [--import-caches-dir <DIR>]` | Create/sync SQLite tables, import Schema 1 entities/WOF names, optionally ingest JSON caches, and compute initial `resolved_names` |
| `resolve` | Recompute `resolved_names`, multi-source `is_verified` status, and `has_conflict` flags across enabled sources |
| `purge-disabled` | Physically delete disabled ODbL source rows/tables (`osm`/`dr5hn`) from SQLite and re-resolve |
| `export [--output <DIR>]` | Export runtime `<lang>.json` packs, `entities_index.json`, `coverage_report.json`, `conflicts_report.json`, and `manifest.json` (default `data/i18n`) |
| `override --id <STABLE_ID> --lang <CODE> --value <TEXT> [--reason <STR>] [--reviewer <STR>]` | Record an auditable manual translation override and re-resolve |
| `query [--id <SID> \| --iso <CODE> \| --wd <QID> \| --gn <ID> \| --name <SUBSTR>] [--limit <N>]` | Inspect entity metadata, authority identifiers, and resolved names per language (`--limit` default `10`) |

---

### 3.3 `i18n_builder.py` — JSON-Direct Language Pack Builder

Builds immutable Schema 1 `<lang>.json` packs directly from a Schema 1 GeoJSON and optional JSON caches (`output` directory must not already exist).

| Option | Default | Description |
| --- | --- | --- |
| `--root <DIR>` | Repository root | Base directory for default input/cache paths |
| `--output <DIR>` | `<root>/data/i18n` | New destination directory (must not exist) |
| `--input <PATH>` | `<root>/data/stitched_global_l2.geojson` | Input Schema 1 GeoJSON |
| `--config <PATH>` | `i18n/config.json` | Language configuration JSON |
| `--concordances <PATH>` | `<root>/data/i18n_work/concordances_i18n.json` | Optional CLDR/Wikidata/GeoNames cache |
| `--enrichment <PATH>` | `<root>/data/i18n_work/concordance_enrichment.json` | Optional recovered `wd`/`gn` ID map |
| `--evidence <PATH>` | `<root>/data/i18n_work/evidence_translations.json` | Optional verified Wikipedia/web evidence JSON |
| `--osm <PATH>` | `<root>/data/i18n_work/osm_i18n.json` | Optional OSM multilingual tag cache |
| `--transliterations <PATH>` | `<root>/data/i18n_work/transliterations_i18n.json` | Optional deterministic transliteration JSON |

---

### 3.4 `prepare_release_languages.py` — Dataset-Bound Pack Generator

Extracts exact administrative unit `stable_id`s from a compiled `.fgb` (or `.geojson`), binds names/concordances from a WOF SQLite database (`geojson` or `originals` table), invokes `i18n_builder.py`, and writes `dataset-binding.json` (`dataset_sha256`) required by `TerraBound/tools/build/release_matrix.py`.

| Option | Required | Description |
| --- | --- | --- |
| `--data <PATH>` | Yes | Built `.fgb` (or `.geojson`) file whose identities will be bound |
| `--raw-records <PATH>` | Yes | WOF SQLite `.db` file providing upstream multilingual properties and concordances |
| `--output <DIR>` | Yes | New output pack directory (also writes sibling `<output>-names-input.geojson`) |

---

### 3.5 `enrich_concordances.py` — CLDR Fetcher, ID Enricher & Pack Query Tool

Provides three subcommands (`cldr`, `enrich-ids`, `query`):

- **`cldr`**: Downloads Unicode CLDR territory (`adm0`) and subdivision (`ISO 3166-2`) names into JSON and optional SQLite DB.
  - Options: `--config <PATH>`, `--db <PATH>`, `--output <PATH>` (`data/i18n_work/concordances_i18n.json`), `--cache-dir <DIR>` (`temp/cldr_cache`), `--refresh` (re-fetch cached files).
- **`enrich-ids`**: Recovers missing `gn:id`, `wd:id`, and `iso3` identifiers via offline GeoNames `allCountries.txt` and Wikidata SPARQL/API.
  - Options: `--input <GEOJSON>` (required), `--db <PATH>`, `--output <PATH>` (`data/i18n_work/concordance_enrichment.json`), `--geonames-all <TXT>`, `--max-distance-km <FLOAT>` (`50.0`), `--resolve-countries`, `--resolve-wd-from-gn`, `--search-wikidata`, `--countries <ISO2,...>`, `--levels <LIST>`, `--limit <N>` (`0` = all).
- **`query`**: Searches exported `<lang>.json` packs by ID or substring.
  - Options: `--packs-dir <DIR>` (`data/i18n`), `--config <PATH>`, `--enrichment <PATH>`, `--id <STABLE_ID>`, `--name <SUBSTR>`, `--country <ISO2>`, `--langs <LIST>`, `--limit <N>` (`10`).

---

### 3.6 `fetch_concordance_i18n.py` — Wikidata & GeoNames Label Fetcher

Batch-resolves multilingual labels, sitelinks, and `P1566`/`P300`/`P298` claims from Wikidata, scans offline GeoNames `alternateNamesV2.txt`, and optionally falls back to GeoNames REST API.

| Option / Env | Default | Description |
| --- | --- | --- |
| `--config <PATH>` | `i18n/config.json` | Language configuration JSON |
| `--db <PATH>` | `data/i18n_work/terrabound_i18n.db` | Optional SQLite warehouse (auto-upserted if file exists) |
| `--input <PATH>` | `data/stitched_global_l2.geojson` | Input Schema 1 GeoJSON |
| `--output <PATH>` | `data/i18n_work/concordances_i18n.json` | Output authority label cache JSON |
| `--enrichment <PATH>` | `data/i18n_work/concordance_enrichment.json` | Optional recovered `wd`/`gn` ID map |
| `--alternate-names <PATH>` | None | Offline GeoNames `alternateNamesV2.txt` path |
| `--geonames-username <USER>` | `$GEONAMES_USERNAME` | Optional GeoNames REST API account username |
| `--countries <ISO2,...>` | All | Optional comma-separated ISO2 country filter |
| `--skip-wikidata` | `false` | Skip online Wikidata `wbgetentities` requests |
| `--refresh-sitelinks` | `false` | Backfill Wikipedia sitelink titles and eponymous `P36`/`P138` seat translations |

---

### 3.7 `enrich_wikidata_standards.py` — National & International Code Enricher

Fetches 40+ national/international standard division codes (ISO 3166-1/2, HASC, NUTS, LAU, FIPS, JIS, INSEE, AGS, GSS, OKTMO, IBGE, etc.) from Wikidata claims for all `wd` QIDs in `terrabound_i18n.db`.
- Options: `--db <PATH>` (`data/i18n_work/terrabound_i18n.db`), `--cache <PATH>` (`data/i18n_work/wikidata_standards_cache.json`), `--workers <N>` (`8`), `--batch-size <N>` (`50`).

---

### 3.8 `osm_enricher.py` — OpenStreetMap Overpass & Nominatim Enricher

Fetches multilingual `name:<lang>` tags and `ISO3166-2` codes from OSM administrative relations.
- Options: `--input <GEOJSON>` (required), `--config <PATH>`, `--db <PATH>`, `--enrichment <PATH>`, `--output <PATH>` (`data/i18n_work/osm_i18n.json`), `--countries <ISO2,...>`, `--batch-size <N>` (`60`), `--max-batches <N>` (`0` = all), `--nominatim-missing`, `--nominatim-limit <N>` (`200`).

---

### 3.9 `fetch_wikipedia_places.py` — Wikipedia Category & Interlanguage Crawler

Traverses Wikipedia subdivision categories per country (with full `colimit=max` / `lllimit=max` continuation pagination), matches pages to Schema 1 entities via Wikidata QID, `STRtree` spatial containment, or unambiguous `(country_code, core_name)` matching, and imports `source_code = 'wikipedia'` translations into `terrabound_i18n.db`.
- Options: `--db <PATH>`, `--config <PATH>`, `--geojson <PATH>` (`temp/stitched_global_latest.geojson`), `--cache <PATH>` (`data/i18n_work/wikipedia_places_cache.json`), `--countries <ISO2,...>`, `--max-depth <N>` (`2`), `--max-pages-per-country <N>` (`300`), `--workers <N>` (`8`), `--from-cache`, `--backfill-from-wikidata` (batch-backfill missing `P625` coordinates and truncated interlanguage links from Wikidata QIDs), `--only-missing-territories`.

---

### 3.10 `ingest_dr5hn.py` — `dr5hn` Countries-States-Cities Importer

Imports local `data/dr5hn/` JSON files (`countries.json`, `states.json`, `counties.json`, `countries+states+cities.json`) into `terrabound_i18n.db` (`source_code = 'dr5hn'`), matching by ISO code, Wikidata QID, or spatial PIP.
- Options: `--db <PATH>`, `--config <PATH>`, `--geojson <PATH>`, `--dr5hn-dir <DIR>` (`data/dr5hn`).

---

### 3.11 `evidence_enricher.py` — Zero-Hallucination Web Evidence Extractor

Extracts bilingual administrative names from Wikipedia tables, interlanguage templates (`{{le}}`, `{{ill}}`, `{{tsl}}`), and native Chinese variant rendering (`zh-cn` / `zh-hk`), enforcing a strict substring verification gate (`evidence_url` + `evidence_quote`).
- Options: `--input <GEOJSON>` (required), `--config <PATH>`, `--db <PATH>`, `--concordances <PATH>`, `--enrichment <PATH>`, `--output <PATH>` (`data/i18n_work/evidence_translations.json`), `--countries <ISO2,...>`, `--langs <LIST>`, `--workers <N>` (`8`), `--search-entities`, `--max-entity-searches <N>` (`50`), plus optional LLM snippet extraction (`--enable-llm`, `--llm-base-url`, `--llm-api-key` or `$LLM_API_KEY`/`$OPENAI_API_KEY`, `--llm-model`).

---

### 3.12 `transliterator.py` — Deterministic Long-Tail Transliterator

Generates rule-tagged phonetic transliterations (`rule` + `input`) strictly for `(entity, lang)` pairs still on `english_fallback` / `local_fallback`. Operates directly on `terrabound_i18n.db` when `--db` exists and `--input` is omitted, or writes `transliterations_i18n.json` when `--input` is given.
- Options: `--config <PATH>`, `--db <PATH>`, `--input <GEOJSON>`, `--concordances <PATH>`, `--enrichment <PATH>`, `--evidence <PATH>`, `--osm <PATH>`, `--output <PATH>` (`data/i18n_work/transliterations_i18n.json`), `--langs <LIST>`.

---

### 3.13 `enrich_zhhk_opencc.py` — Traditional Chinese (`zh-hk`) OpenCC Upgrader

Optional helper (requires `pip install opencc` or `opencc-python-reimplemented`) that upgrades `zh-hk` rows in `terrabound_i18n.db` still on phonetic/English fallback by converting authoritative `zh` names via OpenCC `s2hk` (`rule_id = 'opencc_s2hk'`).
- Options: `--db <PATH>` (`data/i18n_work/terrabound_i18n.db`), `--config <PATH>` (`i18n/config.json`).

---

### 3.14 `apply_resolved_names.py` — Inject Verified `zh`/`en` Names into GeoJSON

Atomically updates built-in `adm0..adm4` `name.zh` and `name.en` fields inside a Schema 1 GeoJSON or directly inside compiled `boundaries_l0.fgb`–`boundaries.fgb` LOD files (via `--lod-dir`, without re-simplifying geometry) from `terrabound_i18n.db` (`resolved_names`).
- Options: `--db <PATH>` (`data/i18n_work/terrabound_i18n.db`), `--input <GEOJSON>`, `--output <GEOJSON>`, `--lod-dir <DIR>` (fast in-place FGB name refresh).
