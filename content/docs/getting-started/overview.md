---
title: Overview & Contracts
description: What TerraBound does, how the two repositories fit together, and key default behaviors to verify before integrating.
weight: 10
---

**TerraBound** is an offline-first administrative boundary reverse-geocoding and full-precision GeoJSON boundary query engine written in Rust. Given prepared administrative polygons, it resolves `(longitude, latitude)` into multi-tier hierarchies (`adm0`–`adm4`) and returns original-precision GeoJSON boundaries by `stable_id`, administrative code, name, or viewport bounding box.

## Two-Repository Architecture

TerraBound separates the core query engine from upstream dataset acquisition so the engine remains pure MIT, zero-dependency, and Bring-Your-Own-Data (BYOD):

| Repository | Responsibility | Output / Contract |
| :--- | :--- | :--- |
| **[TerraBound](https://github.com/TerraGroups/TerraBound)** | Rust core (`InMemoryEngine` & `MmapEngine`), `terrabound-FGBbuilder`, CLI, HTTP server, C ABI, Python SDK, 2D topology auditor (`check_geometry.py`), and release packager. | Consumes Schema 1 GeoJSON / `.fgb` and split `i18n` packs. |
| **[TerraBound-Data](https://github.com/TerraGroups/TerraBound-Data)** | Upstream data acquisition (Who's On First, Natural Earth, HDX COD-AB, Tianditu), permissive polygon backfill, policy-mask stitching, and multi-language dictionary (`i18n`) pipelines. | Produces **Schema 1 GeoJSON** (`EPSG:4326`) and **`manifest.json` + `<lang>.json`** packs. |

Both repositories communicate strictly through those two file contracts—no shared runtime code is required.

## Key Input Requirements & Behavioral Conventions

Review these defaults before integrating TerraBound into production:

| Dimension | Contract & Recommended Practice |
| :--- | :--- |
| **Data Responsibility (BYOD)** | The engine repository bundles only a synthetic MIT test fixture (`data/sample/sample.geojson`, bounds `[0, 0]–[1, 1]`). Real-world coverage, precision, and licensing depend on the datasets you supply or build via `TerraBound-Data`. |
| **Required Input Format** | Validated Schema 1 GeoJSON or compiled `.fgb` in WGS-84 (`EPSG:4326`), closed non-self-intersecting 2D `Polygon`/`MultiPolygon` geometries (polygons crossing `±180°` must be pre-split). |
| **Default Snapping (`allow_snap`)** | Enabled by default (`allow_snap = true`, threshold `50,000 m`, max `100,000 m`) to absorb GPS drift near coastlines and islands (`match_type = "nearest_snap"` with `snap_distance_meters`). **Set `allow_snap = false` if you require strict point-in-polygon containment.** |
| **`no_match` & `"ZZ"` Placeholder** | Out-of-coverage queries return `match_type = "no_match"`, `stable_id = null`, `resolved_level = null`, and placeholder `adm0.code = "ZZ"`. **Always branch on `match_type` and `resolved_level`—never persist `"ZZ"` as a real country.** |
| **Point-to-Boundary Roundtrip** | Every hit returns a globally unique `stable_id` that can be passed directly to the `boundary` API (`stable_id` filter) for $O(1)$ unambiguous boundary retrieval across CLI, HTTP, C ABI, and Python SDK. |
