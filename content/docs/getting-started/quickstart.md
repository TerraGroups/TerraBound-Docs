---
title: 5-Minute Quickstart
description: Build TerraBound, compile the synthetic sample fixture into FlatGeobuf, and run CLI, HTTP, and Docker queries.
weight: 20
---

## Prerequisites

- **Rust** (stable toolchain, 2021 Edition)
- **Python 3.11+** (optional, for the Python SDK, topology auditor, and integration tests)

## 1. Build & Test the Workspace

```bash
git clone https://github.com/TerraGroups/TerraBound.git
cd terrabound
cargo build --workspace --locked
cargo test --workspace --locked
```

## 2. End-to-End Verification with the Synthetic Sample

Use the bundled MIT fixture `data/sample/sample.geojson` (a square test area `[0, 0]–[1, 1]`, `stable_id = "sample_district"`):

```bash
# 1. Compile GeoJSON into an indexed FlatGeobuf (.fgb)
cargo run --locked -p terrabound-FGBbuilder -- --input data/sample/sample.geojson --output target/sample.fgb

# 2. Exact hit at (0.5, 0.5) -> match_type="exact", stable_id="sample_district", resolved_level=3, adm0.code="FR"
cargo run --locked -p terrabound-cli -- resolve --data target/sample.fgb --mode mmap --lon 0.5 --lat 0.5 --snap false --json

# 3. Out-of-coverage at (10.0, 10.0) -> match_type="no_match", stable_id=null, adm0.code="ZZ"
cargo run --locked -p terrabound-cli -- resolve --data target/sample.fgb --mode mmap --lon 10.0 --lat 10.0 --snap false --json

# 4. Retrieve exact GeoJSON boundary by stable_id
cargo run --locked -p terrabound-cli -- boundary --data target/sample.fgb --mode mmap --stable-id sample_district --geojson

# 5. Inspect dataset mode, feature count, and spatial bounds
cargo run --locked -p terrabound-cli -- info --data target/sample.fgb --mode mmap
```

## 3. Start the HTTP Microservice

```bash
# Single full-precision .fgb file
cargo run --locked -p terrabound-server -- --data target/sample.fgb --mode mmap --host 127.0.0.1 --port 8080

# Or build and serve L0–L3 multi-LOD tiers (enforces boundaries.fgb for full-precision point resolution)
cargo run --locked -p terrabound-FGBbuilder -- --input data/sample/sample.geojson --lod-dir temp/lods
cargo run --locked -p terrabound-server -- --lod-dir temp/lods --mode mmap --host 127.0.0.1 --port 8080
```

### Docker

```bash
docker build -t terrabound-server .
docker run --rm -p 8080:8080 terrabound-server
```

## Next Steps

- Embed via C/C++ or Python: [SDK Quickstart](../../sdk/quickstart/)
- Prepare real global or regional datasets: [Data & i18n Pipelines](../../data-pipelines/overview/)
- Inspect full HTTP endpoints, error codes, and operational rules: [Schema & API Reference](../../reference/schema/)
