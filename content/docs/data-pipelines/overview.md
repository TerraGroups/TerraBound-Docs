---
title: Data Pipelines Overview
description: How TerraBound-Data acquires, stitches, and translates administrative boundaries into TerraBound's two file contracts.
weight: 10
---

The **[TerraBound-Data](https://github.com/TerraGroups/TerraBound-Data)** repository provides reproducible Python pipelines for turning upstream GIS datasets into TerraBound-ready inputs.

## Prerequisites

```bash
git clone https://github.com/TerraGroups/TerraBound-Data.git
cd TerraBound-Data
pip install -r requirements.txt
```

## Three Ingestion Paths

```text
  ┌─────────────────────────┐   ┌─────────────────────────────┐   ┌───────────────────────────────┐
  │ Path A: Ready Schema 1  │   │ Path B: Custom GIS GeoJSON  │   │ Path C: Global / Country WOF  │
  │ (e.g. sample.geojson)   │   │ (custom code/name fields)   │   │ (downloader.py + optional     │
  │                         │   │              │              │   │  backfill & local overlays)   │
  └────────────┬────────────┘   │              ▼              │   │               │               │
               │                │       etl/stitcher.py       │   │               ▼               │
               │                │   (without --wof-source)    │   │        etl/stitcher.py        │
               └────────────────┴──────────────┬──────────────┘   └───────────────┬───────────────┘
                                               ▼                                  │
                                  [ Schema 1 GeoJSON (EPSG:4326) ] ◄──────────────┘
                                               │
                    ┌──────────────────────────┼──────────────────────────┐
                    ▼                          ▼                          ▼ (Optional i18n)
       terrabound-FGBbuilder         terrabound-FGBbuilder            i18n/
       (--output <file.fgb>)         (--lod-dir <dir>)          (i18n_builder.py or
       Full-precision .fgb           Progressive L0..L3 .fgb     SQLite run_pipeline.py)
                    │                          │                          │
                    ▼                          ▼                          ▼
     TerraBound/tools/check_geometry.py (2D topology audit)       manifest.json + <lang>.json
```

## Guide Index

- **[ETL & Boundary Stitching](../etl-boundaries/)**: WOF downloader, permissive polygon backfill, authoritative Tianditu China overlay replacement, custom `adm4` import, and disputed-border clipping.
- **[China Villages ADM4–ADM5 Pipeline](../china-villages/)**: Provincial ADM4/ADM5 `.fgb` + `.tbidx` runtime extension shards, CRS de-offsetting (`GCJ-02`/`BD-09` → `WGS-84`), NBS 5-level verification, and Chinese i18n packs.
- **[Multi-Language Dictionaries (i18n)](../i18n-dictionaries/)**: Config-driven and SQLite-backed multilingual pipeline using permissive upstream sources.
- **[ADM0 Country Metadata (`adm0_meta.json`)](../adm0-metadata/)**: Locale-invariant ISO codes, E.164 calling codes, flag emojis, currencies, and postal validation regexes sidecar.
- **[Provenance & License Matrix](../provenance-license/)**: Upstream permissive dataset licenses and attribution requirements.
