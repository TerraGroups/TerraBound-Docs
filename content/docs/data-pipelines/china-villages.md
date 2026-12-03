---
title: "China Villages ADM4–ADM5 Pipeline"
description: "Build provincial ADM4 (township) and ADM5 (village/community) FlatGeobuf extension shards and Chinese i18n packs in TerraBound-Data."
weight: 25
---

The `etl/china_villages/` pipeline in **`TerraBound-Data`** processes provincial village-level (`ADM4` and `ADM4+ADM5`) vector sources into Schema 1 GeoJSON, compiles indexed FlatGeobuf runtime extension shards (`.fgb` + `.tbidx`), aligns `ADM0`–`ADM3` hierarchy metadata against canonical TerraBound boundaries and NBS reference tables, and produces merged Chinese i18n packs.

The compiled `.fgb` + `.tbidx` outputs are mounted dynamically by TerraBound via `--extension` / `--extension-dir` or C/Python SDK without rebuilding global `boundaries.fgb`. See [Runtime ADM4–ADM5 Extensions](../../engine/extensions-adm4-adm5/).

---

## 1. Module Overview

| Script / File | Role |
| --- | --- |
| `process_china_villages.py` | End-to-end orchestrator: extraction, encoding/geometry repair, CRS offset detection, hierarchy inference, Schema 1 streaming, `terrabound-FGBbuilder` compilation, and provincial/national i18n pack generation |
| `repair_and_verify_fgb.py` | Post-build verifier and repair tool aligning `ADM0`–`ADM3` parents against TerraBound's canonical `ADM0`–`ADM3` dataset and NBS reference tables (`2024` + `2010–2023`), regenerating verified `.fgb`/`.tbidx` shards and i18n packs |
| `authority.py` | Authoritative NBS 5-level (`2024` + `2010–2023`) & SAR verification engine (`ProvinceNbsAuthority`), UTF-8/GBK mojibake repair, and Chinese/fallback-English name normalization |
| `crs_detector.py` | Detects pseudo-WGS84 (`GCJ-02` / `BD-09`) coordinate offsets against Tianditu references and applies geometric coordinate de-offsetting (`gcj02_to_wgs84`, `bd09_to_wgs84`) |
| `dbf_reader.py` | Raw byte-level DBF + Shapefile reader handling truncated UTF-8 headers and mixed GBK attribute values |
| `province_rules.py` | Provincial registry (`ProvinceSpec`), dataset selection, deduplication, and field extraction rules covering 33 provincial units |
| `run_pipeline.sh` / `run_repair.sh` | Resource-bounded Linux `systemd-run` wrappers for running the pipeline or repair pass on low-memory hosts |

---

## 2. Usage

> **Prerequisite for Shapefile input**: Reading `.shp` geometries via `dbf_reader.iter_shp_records` requires `pyshp` (`pip install pyshp`).

```bash
# Run full provincial ETL + FGB extension compilation (resume completed provinces)
python etl/china_villages/process_china_villages.py --resume

# Process specific provinces or only merge national i18n & summary reports
python etl/china_villages/process_china_villages.py --provinces guangdong,zhejiang
python etl/china_villages/process_china_villages.py --finalize-only

# Verify & repair compiled FGB shards against canonical ADM0–ADM3 boundaries
python etl/china_villages/repair_and_verify_fgb.py --resume
```

| Flag (`process_china_villages.py` & `repair_and_verify_fgb.py`) | Description |
| --- | --- |
| `--provinces <SLUGS>` | Comma-separated province slugs (defaults to all 33 registered provincial units) |
| `--resume` | Skip provinces already marked complete in `state/progress.json` (or `state/repair_progress.json`) |
| `--finalize-only` | Skip per-province compilation and only regenerate merged national i18n packs and summary reports |
